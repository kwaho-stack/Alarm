package com.gyeotduri.desk.core

import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate

/*
 * 클라우드 동기화 — 데스크톱 cloud.py 와 같은 규칙(같은 Firestore 구조).
 * users/{uid}/events/{id} = {id, base, title, color, time, repeat, days, end, alarm, before, deleted, updatedAt}
 * users/{uid}/lunar/{id}  = {id, title, color, lm, ld, yearly, ly?, deleted, updatedAt}
 * users/{uid}/memos/{id}  = {id, title, body, pin, at, deleted, updatedAt}     (메모장)
 * users/{uid}/meta/sync   = {events, lunar, memos: 고친 횟수}   (올릴 때마다 그 모음 +1 → 다른 기기는 이것 하나만 읽고 바뀐 모음만 조회)
 * 이 기기에서 서버와 마지막으로 맞춘 내용(synced: "events|id" → 정규 JSON)과 비교해 바뀐 것만 주고받음.
 */

/** 정규 모양(키 정렬된 값) — 같은 내용이면 늘 같은 문자열. */
typealias Canon = Map<String, Any>

fun canonEvent(base: LocalDate, e: Ev): Canon? {
    val c = cleanEvent(base, e) ?: return null
    val m = sortedMapOf<String, Any>(
        "base" to base.toString(), "title" to c.title, "color" to c.color, "time" to c.time, "repeat" to c.repeat,
        "days" to c.days, "end" to c.end, "alarm" to c.alarm, "before" to c.before,
    )
    if (c.gid.isNotEmpty()) m["gid"] = c.gid    // 구글 캘린더 일정 번호(있을 때만 → 예전 일정 모양은 그대로)
    if (c.etime.isNotEmpty()) m["etime"] = c.etime   // 끝 시간(있을 때만)
    if (c.memo.isNotEmpty()) m["memo"] = c.memo      // 메모(있을 때만)
    return m
}

fun canonLunar(e: LunarEv): Canon? {
    val c = cleanLunar(e) ?: return null
    val m = sortedMapOf<String, Any>("title" to c.title, "color" to c.color, "lm" to c.lm, "ld" to c.ld, "yearly" to c.yearly)
    if (!c.yearly) m["ly"] = c.ly
    return m
}

fun canonJson(c: Canon): String = c.toSortedMap().entries.joinToString(",", "{", "}") { (k, v) -> JSONObject.quote(k) + ":" + jsonVal(v) }

private fun jsonVal(v: Any?): String = when (v) {
    null -> "null"
    is String -> JSONObject.quote(v)
    is Boolean, is Int, is Long -> v.toString()
    is List<*> -> v.joinToString(",", "[", "]") { jsonVal(it) }
    else -> JSONObject.quote(v.toString())
}

fun flatEvents(events: Map<LocalDate, List<Ev>>): MutableMap<String, Canon> {
    val out = linkedMapOf<String, Canon>()
    for ((b, list) in events) for (e in list) canonEvent(b, e)?.let { if (e.id.isNotEmpty()) out[e.id] = it }
    return out
}

fun flatLunar(items: List<LunarEv>): MutableMap<String, Canon> {
    val out = linkedMapOf<String, Canon>()
    for (e in items) canonLunar(e)?.let { if (e.id.isNotEmpty()) out[e.id] = it }
    return out
}

/** 정규 모양 → 일정(원래 순서 유지). */
fun unflatEvents(flat: Map<String, Canon>): Map<LocalDate, List<Ev>> {
    val out = sortedMapOf<LocalDate, MutableList<Ev>>()
    for ((id, c) in flat) {
        val base = parseDate(c["base"] as? String ?: "") ?: continue
        val e = cleanEvent(base, evFrom(id, c)) ?: continue
        out.getOrPut(base) { mutableListOf() }.add(e)
    }
    return out
}

fun unflatLunar(flat: Map<String, Canon>): List<LunarEv> = flat.mapNotNull { (id, c) -> cleanLunar(lunFrom(id, c)) }

private fun int(v: Any?): Int = when (v) { is Number -> v.toInt(); is String -> v.toIntOrNull() ?: 0; else -> 0 }

private fun evFrom(id: String, f: Map<String, Any?>) = Ev(
    id = id, title = f["title"] as? String ?: "", color = f["color"] as? String ?: "", time = f["time"] as? String ?: "",
    repeat = f["repeat"] as? String ?: "", days = (f["days"] as? List<*>)?.map { int(it) } ?: emptyList(),
    end = f["end"] as? String ?: "", alarm = f["alarm"] == true, before = int(f["before"]), gid = f["gid"] as? String ?: "",
    etime = f["etime"] as? String ?: "", memo = f["memo"] as? String ?: "",
)

private fun lunFrom(id: String, f: Map<String, Any?>) = LunarEv(
    id = id, title = f["title"] as? String ?: "", color = f["color"] as? String ?: "",
    lm = int(f["lm"]), ld = int(f["ld"]), yearly = f["yearly"] != false, ly = int(f["ly"]),
)

// ---------- Firestore REST 값 ----------

fun fsEnc(v: Any?): JSONObject = when (v) {
    null -> JSONObject().put("nullValue", JSONObject.NULL)
    is Boolean -> JSONObject().put("booleanValue", v)
    is Int, is Long -> JSONObject().put("integerValue", v.toString())
    is Double -> JSONObject().put("doubleValue", v)
    is List<*> -> JSONObject().put("arrayValue", JSONObject().put("values", JSONArray(v.map { fsEnc(it) })))
    else -> JSONObject().put("stringValue", v.toString())
}

fun fsDec(f: JSONObject?): Any? {
    if (f == null || f.length() == 0) return null
    val k = f.keys().next()
    return when (k) {
        "integerValue" -> f.optString(k).toLongOrNull() ?: 0L
        "doubleValue" -> f.optDouble(k)
        "booleanValue" -> f.optBoolean(k)
        "nullValue" -> null
        "arrayValue" -> f.optJSONObject(k)?.optJSONArray("values")?.let { a -> (0 until a.length()).map { fsDec(a.optJSONObject(it)) } } ?: emptyList<Any?>()
        "mapValue" -> f.optJSONObject(k)?.optJSONObject("fields")?.let { m -> m.keys().asSequence().associateWith { fsDec(m.optJSONObject(it)) } } ?: emptyMap<String, Any?>()
        else -> f.opt(k)?.toString()   // stringValue · timestampValue
    }
}

/** 서버 문서 하나(받아 온 것). */
data class RemoteDoc(val col: String, val id: String, val fields: Map<String, Any?>, val updated: String?)

fun remoteDoc(col: String, doc: JSONObject): RemoteDoc {
    val fo = doc.optJSONObject("fields") ?: JSONObject()
    val fields = fo.keys().asSequence().associateWith { fsDec(fo.optJSONObject(it)) }
    val id = (fields["id"] as? String)?.takeIf { it.isNotEmpty() } ?: doc.optString("name").substringAfterLast('/')
    val up = (fields["updatedAt"] as? String) ?: doc.optString("updateTime").takeIf { it.isNotEmpty() }
    return RemoteDoc(col, id, fields, up)
}

fun tsOf(s: String?): Instant = runCatching { Instant.parse(s) }.getOrDefault(Instant.EPOCH)

/** 동기화하는 모음(Firestore 컬렉션 이름). */
val KINDS = listOf("events", "lunar", "memos")

/** 문서 이름 …/users/{uid}/{모음}/{id} → 모음(모르는 것이면 null). */
fun docCol(name: String): String? = name.split('/').let { p -> if (p.size >= 2 && p[p.size - 2] in KINDS) p[p.size - 2] else null }

/** 이 기기 동기화 기록: last = 받아 온 가장 새 updatedAt, synced = 서버와 맞춘 내용,
 *  seen = 모음별로 '여기까지는 다 받았다'고 확인한 서버의 고친 횟수(meta). */
data class SyncState(
    val uid: String, var last: String?, val synced: MutableMap<String, String>,
    val seen: MutableMap<String, Long> = linkedMapOf(),
) {
    fun toJson(): String = JSONObject().put("uid", uid).put("last", last ?: JSONObject.NULL)
        .put("synced", JSONObject(synced as Map<*, *>)).put("seen", JSONObject(seen as Map<*, *>)).toString()

    companion object {
        fun parse(text: String?, uid: String): SyncState {
            val o = runCatching { JSONObject(text ?: "") }.getOrNull()
            if (o == null || o.optString("uid") != uid) return SyncState(uid, null, linkedMapOf())
            val s = o.optJSONObject("synced") ?: JSONObject()
            val sn = o.optJSONObject("seen") ?: JSONObject()
            return SyncState(uid, o.optString("last").takeIf { !o.isNull("last") && it.isNotEmpty() },
                s.keys().asSequence().associateWith { s.optString(it) }.toMutableMap(),
                sn.keys().asSequence().associateWith { sn.optLong(it) }.toMutableMap())
        }
    }
}

/**
 * 받아 온 문서를 이 기기 내용(ev·lun: id → 정규 모양)에 반영. 바뀌었으면 true.
 * 데스크톱 cloud.py _sync 의 '받기'와 같은 규칙.
 */
fun applyRemote(
    docs: List<RemoteDoc>, ev: MutableMap<String, Canon>, lun: MutableMap<String, Canon>, st: SyncState,
    mem: MutableMap<String, Canon> = linkedMapOf(),
): Boolean {
    var changed = false
    var newest = st.last
    for (d in docs) {
        val cur = when (d.col) { "events" -> ev; "memos" -> mem; else -> lun }
        if (d.updated != null && (newest == null || tsOf(d.updated) > tsOf(newest))) newest = d.updated
        val key = d.col + "|" + d.id
        if (d.fields["deleted"] == true) {
            if (key !in st.synced) continue   // 이미 지운 것으로 맞춰 둠
            st.synced.remove(key)
            if (cur.remove(d.id) != null) changed = true
            continue
        }
        val c = when (d.col) {
            "events" -> {
                val base = parseDate(d.fields["base"] as? String ?: "") ?: continue
                canonEvent(base, evFrom(d.id, d.fields))
            }
            "memos" -> canonMemo(memoFrom(d.id, d.fields))
            else -> canonLunar(lunFrom(d.id, d.fields))
        }
        c ?: continue
        val j = canonJson(c)
        if (st.synced[key] == j) continue   // 이미 맞춘 내용 → 이 기기에서 고친 게 있으면 그대로
        st.synced[key] = j
        if (cur[d.id] != c) { cur[d.id] = c; changed = true }
    }
    st.last = newest
    return changed
}

/** 올릴 것: 서버와 맞춘 내용과 다른 것(c) · 이 기기에서 지운 것(null). synced 도 함께 갱신. */
fun pendingWrites(
    ev: Map<String, Canon>, lun: Map<String, Canon>, st: SyncState, mem: Map<String, Canon> = emptyMap(),
): List<Pair<String, Canon?>> {
    val now = linkedMapOf<String, Canon>()
    ev.forEach { (k, v) -> now["events|$k"] = v }
    lun.forEach { (k, v) -> now["lunar|$k"] = v }
    mem.forEach { (k, v) -> now["memos|$k"] = v }
    val out = mutableListOf<Pair<String, Canon?>>()
    for ((key, c) in now) {
        val j = canonJson(c)
        if (st.synced[key] != j) { out += key to c; st.synced[key] = j }
    }
    for (key in st.synced.keys.filter { it !in now }) { out += key to null; st.synced.remove(key) }
    return out
}
