package com.gyeotduri.desk.core

import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/*
 * 메모장 — 데스크톱(scheduler.clean_memos · memo.js)과 같은 규칙 · 같은 memos.json 모양 · 같은 Firestore 문서.
 * memos.json = {"items": [{id, title(100자), body(20000자), pin(고정한 때 ms, 0 = 안 함), at(고친 때 ms)}]} 최대 500개
 * users/{uid}/memos/{id} = {id, title, body, pin, at, deleted, updatedAt}
 */

const val NOTE_MAX = 500
const val NOTE_TITLE = 100
const val NOTE_BODY = 20000

data class Memo(val id: String, val title: String = "", val body: String = "", val pin: Long = 0, val at: Long = 0) {
    val isEmpty get() = title.isBlank() && body.isBlank()
}

/** 검증: 줄바꿈 정리 · 길이 자르기 · 제목·본문 다 비면 버림 · 같은 id 는 처음 것만. */
fun cleanMemos(items: List<Memo>): List<Memo> {
    val seen = HashSet<String>()
    val out = ArrayList<Memo>()
    for (m in items.take(NOTE_MAX)) {
        val id = m.id.take(24)
        val title = m.title.replace("\r", "").replace("\n", " ").take(NOTE_TITLE)
        val body = m.body.replace("\r\n", "\n").replace("\r", "\n").take(NOTE_BODY)
        if (id.isEmpty() || id in seen || (title.isBlank() && body.isBlank())) continue
        seen += id
        out += Memo(id, title, body, m.pin.coerceAtLeast(0), m.at.coerceAtLeast(0))
    }
    return out
}

private fun long(v: Any?): Long = when (v) { is Number -> v.toLong(); is String -> v.toLongOrNull() ?: 0L; else -> 0L }

fun memosFromJson(text: String?): List<Memo> {
    val arr = runCatching { JSONObject(text ?: "").optJSONArray("items") }.getOrNull() ?: return emptyList()
    return cleanMemos((0 until arr.length()).mapNotNull { i ->
        arr.optJSONObject(i)?.let { o -> Memo(o.optString("id"), o.optString("title"), o.optString("body"), long(o.opt("pin")), long(o.opt("at"))) }
    })
}

fun memosToJson(items: List<Memo>): String {
    val arr = JSONArray()
    for (m in cleanMemos(items)) arr.put(JSONObject().put("id", m.id).put("title", m.title).put("body", m.body).put("pin", m.pin).put("at", m.at))
    return JSONObject().put("items", arr).toString()
}

// ---------- 동기화용 정규 모양 ----------

fun canonMemo(m: Memo): Canon? {
    val c = cleanMemos(listOf(m.copy(id = m.id.ifEmpty { "x" }))).firstOrNull() ?: return null
    return sortedMapOf<String, Any>("title" to c.title, "body" to c.body, "pin" to c.pin, "at" to c.at)
}

fun flatMemos(items: List<Memo>): MutableMap<String, Canon> {
    val out = linkedMapOf<String, Canon>()
    for (m in items) canonMemo(m)?.let { if (m.id.isNotEmpty()) out[m.id] = it }
    return out
}

fun unflatMemos(flat: Map<String, Canon>): List<Memo> = cleanMemos(flat.map { (id, c) -> memoFrom(id, c) })

fun memoFrom(id: String, f: Map<String, Any?>) =
    Memo(id, f["title"] as? String ?: "", f["body"] as? String ?: "", long(f["pin"]), long(f["at"]))

// ---------- 화면에 보일 글 ----------

/** 목록 이름: 제목 → 본문 첫 줄 → '새 메모'. */
fun memoName(m: Memo): String = m.title.trim().ifEmpty { m.body.lineSequence().map { it.trim() }.firstOrNull { it.isNotEmpty() } ?: "새 메모" }

/** 목록 둘째 줄: 제목이 있으면 본문 첫 줄부터, 없으면(첫 줄이 이름) 그다음 줄부터. */
fun memoPreview(m: Memo): String {
    val lines = m.body.lines().map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
    if (m.title.isBlank() && lines.isNotEmpty()) lines.removeAt(0)
    return lines.joinToString("  ").take(120).ifEmpty { "추가 내용 없음" }
}

/** 고정한 것 먼저, 그다음 최근에 고친 순. */
fun memoSorted(items: List<Memo>): List<Memo> = items.sortedWith(compareByDescending<Memo> { it.pin > 0 }.thenByDescending { it.at })

/** 검색: 제목·본문에 글자가 들어 있으면(대소문자 무시). */
fun memoMatch(m: Memo, q: String): Boolean = q.isBlank() || (m.title + "\n" + m.body).contains(q.trim(), ignoreCase = true)

private fun dayOf(ms: Long, zone: ZoneId): LocalDate = Instant.ofEpochMilli(ms).atZone(zone).toLocalDate()

/** 목록 묶음: 고정됨 · 오늘 · 지난 7일 · 지난 30일 · 그 이전. */
fun memoGroup(m: Memo, now: Long, zone: ZoneId = ZoneId.systemDefault()): String {
    if (m.pin > 0) return "고정됨"
    val days = java.time.temporal.ChronoUnit.DAYS.between(dayOf(m.at, zone), dayOf(now, zone))
    return when {
        days <= 0 -> "오늘"
        days < 7 -> "지난 7일"
        days < 31 -> "지난 30일"
        else -> "그 이전"
    }
}

private fun ampm(h: Int, mi: Int) = (if (h < 12) "오전 " else "오후 ") + (if (h % 12 == 0) 12 else h % 12) + ":" + mi.toString().padStart(2, '0')

/** 목록의 짧은 때: 오늘이면 '오후 2:05' · 어제 · 요일 · 12.18 · 25.12.18 */
fun memoShortWhen(at: Long, now: Long, zone: ZoneId = ZoneId.systemDefault()): String {
    if (at <= 0) return ""
    val t = Instant.ofEpochMilli(at).atZone(zone)
    val d = t.toLocalDate()
    val today = dayOf(now, zone)
    val days = java.time.temporal.ChronoUnit.DAYS.between(d, today)
    return when {
        days <= 0 -> ampm(t.hour, t.minute)
        days == 1L -> "어제"
        days < 7 -> "일월화수목금토"[d.dayOfWeek.value % 7] + "요일"
        d.year == today.year -> "${d.monthValue}.${d.dayOfMonth}"
        else -> "${d.year % 100}.${d.monthValue}.${d.dayOfMonth}"
    }
}

/** 편집 화면의 긴 때: '12월 20일 (일) 오후 2:05'(올해가 아니면 앞에 연도). */
fun memoLongWhen(at: Long, now: Long, zone: ZoneId = ZoneId.systemDefault()): String {
    if (at <= 0) return ""
    val t = Instant.ofEpochMilli(at).atZone(zone)
    val y = if (t.year == dayOf(now, zone).year) "" else "${t.year}년 "
    return y + "${t.monthValue}월 ${t.dayOfMonth}일 (" + "일월화수목금토"[t.dayOfWeek.value % 7] + ") " + ampm(t.hour, t.minute)
}

/** 글머리 이어 쓰기: 줄바꿈을 막 넣은 자리(cursor)의 앞줄이 '- · • · 1.' 로 시작하면 새 줄에도 붙임.
 *  글머리만 있던 줄에서 줄바꿈하면 그 글머리를 지움. 바뀐 (글, 커서)를 돌려주고, 아니면 null. */
fun bulletContinue(old: String, new: String, cursor: Int): Pair<String, Int>? {
    if (new.length != old.length + 1 || cursor < 1 || cursor > new.length || new[cursor - 1] != '\n') return null
    val ls = new.lastIndexOf('\n', cursor - 2) + 1
    val line = new.substring(ls, cursor - 1)
    val m = Regex("^(\\s*)([-•*·□※]|\\d{1,3}[.)])\\s").find(line) ?: return null
    if (line.trim() == m.value.trim()) {   // 빈 글머리 줄 → 글머리와 줄바꿈 지움
        return (new.substring(0, ls) + new.substring(cursor)) to ls
    }
    var mark = m.groupValues[2]
    Regex("^(\\d+)([.)])$").find(mark)?.let { mark = (it.groupValues[1].toInt() + 1).toString() + it.groupValues[2] }
    val ins = m.groupValues[1] + mark + " "
    return (new.substring(0, cursor) + ins + new.substring(cursor)) to (cursor + ins.length)
}
