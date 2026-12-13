package com.gyeotduri.desk.core

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId

/**
 * 구글 캘린더 일정 → 곁두리 일정(가져오기 한 번 하고 끝). PC(app/gcal.py) · 웹(web/gimport.js)과 같은 규칙.
 *  - 곁두리 id = "g" + sha1(구글 일정 번호) 앞 16자, 구글 번호는 gid 칸 → 어느 기기에서 가져와도 하나
 *  - 매일 · 매주(요일) · 매월(같은 날) · 매년 반복은 반복 일정 하나로, 나머지 반복은 회차마다 따로
 */
object GImport {
    const val SCOPE = "https://www.googleapis.com/auth/calendar.events"
    const val API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
    private val DOW = listOf("SU", "MO", "TU", "WE", "TH", "FR", "SA")
    private val COLOR = mapOf("2" to "green", "3" to "prism", "4" to "pink", "5" to "amber", "6" to "amber",
        "7" to "teal", "9" to "blue", "10" to "green", "11" to "red")
    private val B32HEX = "0123456789ABCDEFGHIJKLMNOPQRSTUV"

    data class Rule(val repeat: String, val days: List<Int>, val ok: Boolean)
    data class Item(val gid: String, val base: LocalDate, val ev: Ev, val ok: Boolean)

    fun appId(gid: String): String =
        "g" + MessageDigest.getInstance("SHA-1").digest(gid.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }.take(16)

    /** 예전 양방향 연동이 구글에 올린 곁두리 일정 복사본(gdk + base32hex(곁두리 id)). */
    fun oldCopy(gid: String): Boolean {
        if (!Regex("^gdk[0-9a-v]+$").matches(gid)) return false
        val bits = StringBuilder()
        gid.substring(3).uppercase().forEach { bits.append(Integer.toBinaryString(B32HEX.indexOf(it)).padStart(5, '0')) }
        val bytes = (0 until bits.length / 8).map { bits.substring(it * 8, it * 8 + 8).toInt(2).toByte() }.toByteArray()
        val dec = Charsets.UTF_8.newDecoder()
        val t = runCatching { dec.decode(java.nio.ByteBuffer.wrap(bytes)).toString() }.getOrNull() ?: return false
        return t.isNotEmpty() && t.length <= 24 && t.none { it.code < 0x20 }
    }

    private fun jsDow(d: LocalDate) = d.dayOfWeek.value % 7

    fun parseRule(rec: JSONArray?, base: LocalDate): Rule {
        val rules = (0 until (rec?.length() ?: 0)).map { rec!!.optString(it) }.filter { it.uppercase().startsWith("RRULE:") }
        if (rules.isEmpty()) return Rule("", emptyList(), true)
        if (rules.size > 1) return Rule("", emptyList(), false)
        val p = rules[0].substring(6).uppercase().split(";").mapNotNull { kv ->
            val i = kv.indexOf('='); if (i > 0) kv.substring(0, i) to kv.substring(i + 1) else null
        }.toMap().toMutableMap()
        val f = p.remove("FREQ") ?: ""
        p.remove("WKST")
        if ((p.remove("INTERVAL") ?: "1") != "1" || "COUNT" in p || "UNTIL" in p) return Rule("", emptyList(), false)
        val no = Rule("", emptyList(), false)
        return when {
            f == "DAILY" && p.isEmpty() -> Rule("weekly", (0..6).toList(), true)
            f == "WEEKLY" && p.keys.all { it == "BYDAY" } -> {
                val ds = (p["BYDAY"] ?: "").split(",").map { it.trim() }.filter { it.isNotEmpty() }
                if (ds.any { it !in DOW }) no
                else Rule("weekly", ds.map { DOW.indexOf(it) }.distinct().sorted().ifEmpty { listOf(jsDow(base)) }, true)
            }
            f == "MONTHLY" && (p.isEmpty() || p == mapOf("BYMONTHDAY" to base.dayOfMonth.toString())) -> Rule("monthly", emptyList(), true)
            f == "YEARLY" && (p.isEmpty() || p == mapOf("BYMONTH" to base.monthValue.toString()) ||
                p == mapOf("BYMONTH" to base.monthValue.toString(), "BYMONTHDAY" to base.dayOfMonth.toString())) ->
                Rule("yearly", emptyList(), true)
            else -> no
        }
    }

    private fun hm(t: java.time.LocalDateTime) = "%02d:%02d".format(t.hour, t.minute)

    /** 구글 일정 하나 → Item(id 는 appId). 못 바꾸면 null. zone: 이 기기 시간대. */
    fun fromGoogle(g: JSONObject, zone: ZoneId = ZoneId.systemDefault(), withRule: Boolean = true): Item? {
        val gid = g.optString("id")
        val s = g.optJSONObject("start") ?: return null
        val e = g.optJSONObject("end") ?: JSONObject()
        var time = ""; var etime = ""
        val base: LocalDate
        var endD: LocalDate
        try {
            if (s.optString("date").isNotEmpty()) {
                base = LocalDate.parse(s.optString("date"))
                endD = e.optString("date").takeIf { it.isNotEmpty() }?.let { LocalDate.parse(it).minusDays(1) } ?: base
            } else if (s.optString("dateTime").isNotEmpty()) {
                val sd = OffsetDateTime.parse(s.optString("dateTime")).atZoneSameInstant(zone).toLocalDateTime()
                base = sd.toLocalDate(); time = hm(sd)
                val ee = e.optString("dateTime").takeIf { it.isNotEmpty() }
                    ?.let { OffsetDateTime.parse(it).atZoneSameInstant(zone).toLocalDateTime() } ?: sd
                endD = if (ee > sd) ee.minusMinutes(1).toLocalDate() else base   // 자정에 끝나면 그 전날까지
                if (ee > sd) etime = if (ee.toLocalDate() > endD) "23:59" else hm(ee)
            } else return null
        } catch (ex: Exception) {
            return null
        }
        val r = if (withRule) parseRule(g.optJSONArray("recurrence"), base) else Rule("", emptyList(), true)
        val rem = g.optJSONObject("reminders") ?: JSONObject()
        val ov = rem.optJSONArray("overrides") ?: JSONArray()
        val pops = (0 until ov.length()).mapNotNull { ov.optJSONObject(it) }
            .filter { it.optString("method") == "popup" && it.opt("minutes") is Int }.map { it.getInt("minutes") }
        val alarm = time.isNotEmpty() && pops.isNotEmpty() && !rem.optBoolean("useDefault")
        val m = pops.minOrNull() ?: 0
        val before = if (alarm) BEFORES.minByOrNull { kotlin.math.abs(it - m) } ?: 0 else 0
        val ev = Ev(
            id = appId(gid), title = g.optString("summary").trim().ifEmpty { "(제목 없음)" },
            color = COLOR[g.opt("colorId")?.toString() ?: ""] ?: "", time = time,
            repeat = if (r.ok) r.repeat else "", days = if (r.ok) r.days else emptyList(),
            end = if (endD > base) endD.toString() else "", alarm = alarm, before = before, gid = gid, etime = etime,
        )
        return Item(gid, base, ev, r.ok)
    }
}
