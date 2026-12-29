package com.gyeotduri.desk.core

import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate

/**
 * 일정·음력 일정 — 데스크톱 프로그램(scheduler.clean_events / clean_lunar)과 같은 모양.
 * 저장: {"YYYY-MM-DD"(시작일): [{id, title, color, time, repeat, days, end, alarm, before}]}
 */
data class Ev(
    val id: String,
    val title: String,
    val color: String = "",       // "" = 보라, green·amber·blue·red·pink·teal·prism
    val time: String = "",        // "HH:MM" | "" (하루 종일)
    val repeat: String = "",      // "" | weekly | monthly | yearly
    val days: List<Int> = emptyList(),   // 매주 반복 요일(0 = 일요일)
    val end: String = "",         // 기간 일정의 끝날 "YYYY-MM-DD" | ""
    val alarm: Boolean = false,
    val before: Int = 0,          // 알림: 0·5·10·30·60분 전
    val gid: String = "",         // 구글 캘린더에서 가져온 일정의 구글 번호(그 밖엔 "")
    val etime: String = "",       // 끝 시간 "HH:MM"(끝날 = end, 없으면 시작일) | ""
    val memo: String = "",        // 메모(여러 줄, 1000자) | ""
)

data class LunarEv(
    val id: String,
    val title: String,
    val color: String = "",
    val lm: Int,                  // 음력 월
    val ld: Int,                  // 음력 일
    val yearly: Boolean = true,
    val ly: Int = 0,              // 한 번만일 때 음력 해
)

val COLORS = listOf("", "green", "amber", "blue", "red", "pink", "teal", "prism")
/** 받아 두는 색: 고르는 색 + 데스크톱의 슈퍼 일정(휴대폰에서는 보라로 보이고, 고쳐도 색이 지워지지 않게). */
val KNOWN_COLORS = COLORS + "super"
val REPEATS = listOf("", "weekly", "monthly", "yearly")
val BEFORES = listOf(0, 5, 10, 30, 60)
const val MAX_SPAN_DAYS = 366
const val TITLE_MAX = 40
const val MEMO_MAX = 1000

private val TIME_RE = Regex("^([01]\\d|2[0-3]):[0-5]\\d$")
private val DATE_RE = Regex("^\\d{4}-\\d{2}-\\d{2}$")
private val GID_RE = Regex("^[A-Za-z0-9_@.\\-]{1,200}$")

fun parseDate(s: String): LocalDate? = if (DATE_RE.matches(s)) runCatching { LocalDate.parse(s) }.getOrNull() else null

/** 데스크톱 clean_events 와 같은 검증(이상한 값은 버리거나 기본값). */
fun cleanEvent(base: LocalDate, e: Ev): Ev? {
    val title = e.title.trim().take(TITLE_MAX)
    if (title.isEmpty()) return null
    val id = e.id.take(24).ifEmpty { newId() }
    val time = if (TIME_RE.matches(e.time)) e.time else ""
    val end = parseDate(e.end)?.takeIf { it > base && it <= base.plusDays(MAX_SPAN_DAYS - 1L) }?.toString() ?: ""
    val repeat = if (end.isNotEmpty()) "" else e.repeat.takeIf { it in REPEATS } ?: ""
    val days = if (repeat == "weekly") e.days.filter { it in 0..6 }.distinct().sorted() else emptyList()
    return Ev(
        id = id, title = title, color = e.color.takeIf { it in KNOWN_COLORS } ?: "", time = time, repeat = repeat,
        days = days, end = end, alarm = e.alarm && time.isNotEmpty(), before = if (e.before in BEFORES && time.isNotEmpty()) e.before else 0,
        gid = if (GID_RE.matches(e.gid)) e.gid else "",
        etime = cleanEtime(time, end, e.etime),
        memo = e.memo.take(MEMO_MAX).takeIf { it.isNotBlank() } ?: "",   // 데스크톱처럼: 비어 있으면 없음
    )
}

/** 끝 시간: 시간 있는 일정만, 하루짜리면 시작보다 늦어야(데스크톱 clean_events 와 같음). */
fun cleanEtime(time: String, end: String, etime: String): String =
    if (time.isNotEmpty() && TIME_RE.matches(etime) && (end.isNotEmpty() || etime > time)) etime else ""

fun cleanLunar(e: LunarEv): LunarEv? {
    val title = e.title.trim().take(TITLE_MAX)
    if (title.isEmpty() || e.lm !in 1..12 || e.ld !in 1..30) return null
    return LunarEv(e.id.take(24).ifEmpty { newId() }, title, e.color.takeIf { it in COLORS } ?: "", e.lm, e.ld, e.yearly,
        if (e.yearly) 0 else e.ly)
}

/** 데스크톱과 같은 id: 만든 시각(36진수 8자리) + 무작위 4자리 = 12자. */
fun newId(now: Long = System.currentTimeMillis()): String {
    val r = (0 until 4).map { "0123456789abcdefghijklmnopqrstuvwxyz"[(Math.random() * 36).toInt()] }.joinToString("")
    return now.toString(36) + r
}

/** 일정을 만든 때(id 앞 8자리). 알 수 없으면 0(맨 앞). */
fun made(id: String): Long =
    if (Regex("^[0-9a-z]{12}$").matches(id)) id.substring(0, 8).toLongOrNull(36) ?: 0L else 0L

// ---------- JSON (데스크톱 events.json · lunar.json 과 같은 모양) ----------

fun eventsFromJson(text: String?): Map<LocalDate, List<Ev>> {
    val out = sortedMapOf<LocalDate, List<Ev>>()
    val o = runCatching { JSONObject(text ?: "{}") }.getOrNull() ?: return out
    for (k in o.keys()) {
        val base = parseDate(k) ?: continue
        val arr = o.optJSONArray(k) ?: continue
        val list = mutableListOf<Ev>()
        for (i in 0 until arr.length()) {
            val j = arr.optJSONObject(i) ?: continue
            val days = j.optJSONArray("days")?.let { a -> (0 until a.length()).map { a.optInt(it, -1) } } ?: emptyList()
            cleanEvent(base, Ev(
                id = j.optString("id"), title = j.optString("title"), color = j.optString("color"),
                time = j.optString("time"), repeat = j.optString("repeat"), days = days, end = j.optString("end"),
                alarm = j.optBoolean("alarm"), before = j.optInt("before"), gid = j.optString("gid"),
                etime = j.optString("etime"), memo = j.optString("memo"),
            ))?.let(list::add)
        }
        if (list.isNotEmpty()) out[base] = list
    }
    return out
}

fun eventsToJson(data: Map<LocalDate, List<Ev>>): String {
    val o = JSONObject()
    for ((base, list) in data.toSortedMap()) {
        if (list.isEmpty()) continue
        val arr = JSONArray()
        list.forEach { e ->
            arr.put(JSONObject().apply {
                put("id", e.id); put("title", e.title); put("color", e.color); put("time", e.time)
                put("repeat", e.repeat); put("days", JSONArray(e.days)); put("end", e.end)
                put("alarm", e.alarm); put("before", e.before)
                if (e.gid.isNotEmpty()) put("gid", e.gid)
                if (e.etime.isNotEmpty()) put("etime", e.etime)
                if (e.memo.isNotEmpty()) put("memo", e.memo)
            })
        }
        o.put(base.toString(), arr)
    }
    return o.toString()
}

fun lunarFromJson(text: String?): List<LunarEv> {
    val arr = runCatching { JSONArray(text ?: "[]") }.getOrNull() ?: return emptyList()
    return (0 until arr.length()).mapNotNull { i ->
        val j = arr.optJSONObject(i) ?: return@mapNotNull null
        cleanLunar(LunarEv(j.optString("id"), j.optString("title"), j.optString("color"), j.optInt("lm"), j.optInt("ld"),
            j.optBoolean("yearly", true), j.optInt("ly")))
    }
}

fun lunarToJson(list: List<LunarEv>): String {
    val arr = JSONArray()
    list.forEach { e ->
        arr.put(JSONObject().apply {
            put("id", e.id); put("title", e.title); put("color", e.color); put("lm", e.lm); put("ld", e.ld)
            put("yearly", e.yearly); put("ly", e.ly)
        })
    }
    return arr.toString()
}

/** 숫자만 쳐도 시각으로: "9"→"09:00", "930"→"09:30", "1430"→"14:30", ""→"" (하루 종일). 잘못되면 null. */
fun normalizeTime(input: String): String? {
    val d = input.filter { it.isDigit() }
    if (d.isEmpty()) return ""
    val (h, m) = when (d.length) {
        1, 2 -> d.toInt() to 0
        3 -> d.substring(0, 1).toInt() to d.substring(1).toInt()
        4 -> d.substring(0, 2).toInt() to d.substring(2).toInt()
        else -> return null
    }
    if (h !in 0..23 || m !in 0..59) return null
    return "%02d:%02d".format(h, m)
}

/** 입력 중 모양: 숫자 3~4자리면 가운데 ':' ("143" → "1:43", "1430" → "14:30"). */
fun timeDraft(input: String): String {
    val d = input.filter { it.isDigit() }.take(4)
    return when (d.length) { 3 -> d.substring(0, 1) + ":" + d.substring(1); 4 -> d.substring(0, 2) + ":" + d.substring(2); else -> d }
}
