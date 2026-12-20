package com.gyeotduri.desk.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.SecureRandom

/**
 * 실시간 연결 — 카톡처럼 Firestore 와 연결 하나를 열어 두고(웹 SDK 와 같은 WebChannel 방식)
 * 이 계정의 일정이 바뀌면 서버가 바로 알려 줌. 알림을 받으면 평소 동기화(바뀐 것만 받기)를 곧바로 돌림.
 * 지켜보는 건 '마지막으로 맞춘 시각 이후 바뀐 문서'뿐이라 다시 붙어도 읽기(요금)가 거의 없음.
 * 데스크톱 cloud.py 의 _listen_once 와 같은 흐름.
 */

/** 응답 조각 풀기: '길이\n' + JSON 이 이어서 옴(길이 = UTF-16 글자 수 = 자바 String 길이). */
class LiveChunks {
    private val buf = StringBuilder()

    fun feed(text: String): List<JSONArray> {
        buf.append(text)
        val out = ArrayList<JSONArray>()
        while (true) {
            val nl = buf.indexOf("\n")
            if (nl < 0) break
            val n = buf.substring(0, nl).trim().toIntOrNull() ?: throw IllegalStateException("bad chunk")
            if (buf.length < nl + 1 + n) break
            out.add(JSONArray(buf.substring(nl + 1, nl + 1 + n)))
            buf.delete(0, nl + 1 + n)
        }
        return out
    }
}

enum class LiveEvent { CHANGED, ERROR, CLOSE }

/** current = 처음 결과를 다 받은 target 번호들 · pending = 처음 결과에 문서가 있었는지(있으면 다 받은 뒤 한 번 맞춤).
 *  docs = 알림에 통째로 실려 온 바뀐 문서(따로 조회할 필요 없음) · noDoc = 내용 없이 알림만 온 것이 있었는지(조회해서 맞춤). */
class LiveState(val targets: Set<Int>) {
    var aid = 0L
    val current = mutableSetOf<Int>()
    var pending = false
    val docs = ArrayList<JSONObject>()
    var noDoc = false
    val isCurrent get() = current.containsAll(targets)
}

/** 서버가 보낸 [번호, 내용] 묶음 해석. */
fun liveEvents(arrays: List<JSONArray>, st: LiveState): LiveEvent? {
    var result: LiveEvent? = null
    for (item in arrays) {
        if (item.length() < 2) continue
        st.aid = item.optLong(0, st.aid)
        val body = item.opt(1)
        if (body is JSONObject) return LiveEvent.ERROR                 // {"__sm__": {"status": …}} = 오류
        if (body !is JSONArray) continue
        for (i in 0 until body.length()) {
            val m = body.opt(i)
            if (m == "close" || m == "stop") return LiveEvent.CLOSE
            if (m !is JSONObject) continue
            val tc = m.optJSONObject("targetChange")
            if (tc != null) {
                val type = tc.optString("targetChangeType")
                if (tc.has("cause") || type == "REMOVE") return LiveEvent.ERROR
                if (type == "CURRENT") {
                    val ids = tc.optJSONArray("targetIds")
                    if (ids == null || ids.length() == 0) st.current.addAll(st.targets)
                    else for (j in 0 until ids.length()) st.current.add(ids.optInt(j))
                    if (st.isCurrent && st.pending) { st.pending = false; result = LiveEvent.CHANGED }
                }
                continue
            }
            if (m.has("documentChange") || m.has("documentDelete") || m.has("documentRemove")) {
                val doc = m.optJSONObject("documentChange")?.optJSONObject("document")
                if (doc != null && doc.optString("name").isNotEmpty()) st.docs.add(doc) else st.noDoc = true
                if (st.isCurrent) result = LiveEvent.CHANGED else st.pending = true
            }
        }
    }
    return result
}

/** events · lunar · memos 에서 since 이후 바뀐 문서만 지켜보는 요청(target 2 · 4 · 6). */
fun liveTargets(project: String, uid: String, since: String?): List<JSONObject> {
    val db = "projects/$project/databases/(default)"
    return KINDS.mapIndexed { i, col ->
        val q = JSONObject().put("from", JSONArray().put(JSONObject().put("collectionId", col)))
        if (since != null) q.put("where", JSONObject().put("fieldFilter", JSONObject()
            .put("field", JSONObject().put("fieldPath", "updatedAt"))
            .put("op", "GREATER_THAN")
            .put("value", JSONObject().put("timestampValue", since))))
        JSONObject().put("database", db).put("addTarget", JSONObject().put("targetId", 2 + 2 * i)
            .put("query", JSONObject().put("parent", "$db/documents/users/$uid").put("structuredQuery", q)))
    }
}

/**
 * 연결 한 번(막히는 함수 — IO 스레드에서). abort() 로 다른 스레드에서 끊을 수 있음.
 * 돌려줌: true = 정상적으로 다시 열면 됨(서버가 닫음 · stop() 이 true) / false = 오류(쉬었다가 다시).
 */
class LiveSession(private val project: String) {
    @Volatile private var conn: HttpURLConnection? = null
    @Volatile private var aborted = false
    private val rnd = SecureRandom()

    fun abort() { aborted = true; runCatching { conn?.disconnect() } }

    private fun url(q: Map<String, String>): String {
        val all = LinkedHashMap<String, String>()
        all["database"] = "projects/$project/databases/(default)"; all["VER"] = "8"
        all.putAll(q)
        all["zx"] = java.lang.Long.toHexString(rnd.nextLong() and 0xFFFFFFFFFFFFL); all["t"] = "1"
        return LISTEN_URL + "?" + all.entries.joinToString("&") { (k, v) -> enc(k) + "=" + enc(v) }
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    /** onChanged(바뀐 문서들, 내용 없는 알림이 있었는지) */
    fun run(token: String, uid: String, since: String?, onLive: () -> Unit, onChanged: (List<JSONObject>, Boolean) -> Unit, stop: () -> Boolean): Boolean {
        val msgs = liveTargets(project, uid, since)
        val form = buildString {
            append("count=").append(msgs.size).append("&ofs=0")
            msgs.forEachIndexed { i, m -> append("&req").append(i).append("___data__=").append(enc(m.toString())) }
        }
        val st = LiveState(msgs.map { it.getJSONObject("addTarget").getInt("targetId") }.toSet())
        // 1) 손잡기: 지켜볼 것 보내고 연결 번호(SID) 받기
        val h = open(url(mapOf("RID" to (10000 + rnd.nextInt(80000)).toString(), "CVER" to "22", "X-HTTP-Session-Id" to "gsessionid")), token)
        val sid: String
        val gsid: String
        try {
            h.requestMethod = "POST"; h.doOutput = true
            h.setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            h.setRequestProperty("google-cloud-resource-prefix", "projects/$project/databases/(default)")
            h.outputStream.use { it.write(form.toByteArray(Charsets.UTF_8)) }
            if (h.responseCode !in 200..299) return false
            gsid = h.getHeaderField("X-HTTP-Session-Id").orEmpty()
            val first = LiveChunks().feed(h.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() })
            val items = first.flatMap { c -> (0 until c.length()).mapNotNull { c.optJSONArray(it) } }
            sid = items.firstOrNull()?.optJSONArray(1)?.optString(1).orEmpty()
            when (liveEvents(items, st)) {
                LiveEvent.ERROR -> return false
                LiveEvent.CHANGED -> take(st, onChanged)
                else -> {}
            }
            if (sid.isEmpty()) return false
        } finally { h.disconnect() }
        // 2) 받기: 서버가 붙잡고 있다가 바뀌면 바로 보냄(30초마다 '살아 있음', 1분쯤마다 다시 요청)
        while (!aborted) {
            val q = linkedMapOf("RID" to "rpc", "SID" to sid, "CI" to "0", "AID" to st.aid.toString(), "TYPE" to "xmlhttp")
            if (gsid.isNotEmpty()) q["gsessionid"] = gsid
            val c = open(url(q), token)
            try {
                if (c.responseCode !in 200..299) return false
                val rd = InputStreamReader(c.inputStream, Charsets.UTF_8)
                val chunks = LiveChunks()
                val cb = CharArray(8192)
                while (true) {
                    val n = rd.read(cb)
                    if (n < 0) break
                    val arrays = chunks.feed(String(cb, 0, n)).flatMap { a -> (0 until a.length()).mapNotNull { a.optJSONArray(it) } }
                    when (liveEvents(arrays, st)) {
                        LiveEvent.ERROR -> return false
                        LiveEvent.CLOSE -> return true
                        LiveEvent.CHANGED -> take(st, onChanged)
                        null -> {}
                    }
                    if (st.isCurrent) onLive()
                    if (stop()) return true
                }
            } finally { c.disconnect() }
            if (stop()) return true
        }
        return true
    }

    private fun take(st: LiveState, onChanged: (List<JSONObject>, Boolean) -> Unit) {
        val docs = ArrayList(st.docs); val noDoc = st.noDoc
        st.docs.clear(); st.noDoc = false
        onChanged(docs, noDoc)
    }

    private fun open(u: String, token: String): HttpURLConnection =
        (URL(u).openConnection() as HttpURLConnection).apply {
            connectTimeout = 20_000; readTimeout = 75_000; useCaches = false
            setRequestProperty("Authorization", "Bearer $token")
            conn = this
            if (aborted) disconnect()
        }

    companion object {
        const val LISTEN_URL = "https://firestore.googleapis.com/google.firestore.v1.Firestore/Listen/channel"
    }
}
