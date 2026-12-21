package com.gyeotduri.desk.core

import org.json.JSONObject

/*
 * 이전 버전 막기(원격 차단) — 데스크톱 policy.py 와 같은 규칙.
 * 서버 설정(GitHub 고정 릴리스 'policy' 의 policy.json):
 *   {"android": {"min": "0.1.45", "ban": "0.1.40"}, "msg": "관리자 문구"}
 *   · min: 이보다 낮으면 '업데이트해야 쓸 수 있음' · ban: 이 버전 이하는 영구 금지(업데이트도 안 됨)
 * 인터넷이 안 돼 확인을 못 하면: 마지막 확인 뒤 4일째부터 알림, 7일이 지나면 막음.
 */

const val POLICY_KEY = "android"
const val POLICY_WARN_DAYS = 4
const val POLICY_GRACE_DAYS = 7
const val DAY_MS = 86_400_000L

enum class PMode { OK, WARN, UPDATE, BAN, STALE }

data class PolicyState(
    val mode: PMode,
    val current: String,
    val need: String = "",
    val msg: String = "",
    val daysLeft: Int = 0,
) {
    val blocked get() = mode == PMode.UPDATE || mode == PMode.BAN || mode == PMode.STALE
}

/** "v0.1.37" / "0.1.37" → [0, 1, 37]. 형식이 아니면 null. */
fun parseVer(v: String?): List<Int>? {
    val s = v?.trim()?.trimStart('v', 'V') ?: return null
    if (s.isEmpty()) return null
    val p = s.split('.')
    if (p.any { it.isEmpty() || !it.all(Char::isDigit) }) return null
    return p.map { it.toIntOrNull() ?: return null }
}

fun cmpVer(a: List<Int>, b: List<Int>): Int {
    for (i in 0 until maxOf(a.size, b.size)) {
        val d = (a.getOrNull(i) ?: 0).compareTo(b.getOrNull(i) ?: 0)
        if (d != 0) return d
    }
    return 0
}

/** 설정 · 플랫폼 · 지금 버전 → (상태, 필요한 버전, 문구). */
fun policyEval(pol: JSONObject?, key: String, cur: String): Triple<PMode, String, String> {
    val p = pol?.optJSONObject(key)
    val msg = (p?.optString("msg").orEmpty().ifEmpty { pol?.optString("msg").orEmpty() }).take(200)
    val c = parseVer(cur) ?: return Triple(PMode.OK, "", msg)
    val ban = parseVer(p?.optString("ban"))
    val mn = parseVer(p?.optString("min"))
    if (ban != null && cmpVer(c, ban) <= 0) return Triple(PMode.BAN, "", msg)
    if (mn != null && cmpVer(c, mn) < 0) return Triple(PMode.UPDATE, p!!.optString("min").trimStart('v', 'V'), msg)
    return Triple(PMode.OK, "", msg)
}

/** 이 기기에 남기는 기록: 처음 켠 때 · 마지막으로 확인한 때 · 마지막 설정 · 영구 금지된 버전. */
class PolicyStore(
    var first: Long = 0,
    var okAt: Long = 0,
    var policy: JSONObject? = null,
    var banned: String = "",
    var msg: String = "",
) {
    fun toJson(): String = JSONObject().put("first", first).put("okAt", okAt).put("policy", policy ?: JSONObject())
        .put("banned", banned).put("msg", msg).toString()

    companion object {
        fun parse(text: String?): PolicyStore {
            val o = runCatching { JSONObject(text ?: "") }.getOrNull() ?: return PolicyStore()
            return PolicyStore(o.optLong("first"), o.optLong("okAt"), o.optJSONObject("policy"), o.optString("banned"), o.optString("msg"))
        }
    }
}

/** 받은 설정을 기록에 반영. 금지 버전이면 영구 기록. */
fun policyReceived(s: PolicyStore, pol: JSONObject, key: String, cur: String, now: Long) {
    s.policy = pol
    s.okAt = now
    val (mode, _, msg) = policyEval(pol, key, cur)
    if (mode == PMode.BAN) { s.banned = cur; s.msg = msg }
}

fun policyCompute(s: PolicyStore, key: String, cur: String, now: Long): PolicyState {
    val c = parseVer(cur)
    val b = parseVer(s.banned)
    if (c != null && b != null && cmpVer(c, b) <= 0) return PolicyState(PMode.BAN, cur, msg = s.msg)
    val (mode, need, msg) = policyEval(s.policy, key, cur)
    if (mode != PMode.OK) return PolicyState(mode, cur, need, msg)
    val last = maxOf(s.okAt, s.first)
    val days = (now - last).toDouble() / DAY_MS
    if (days > POLICY_GRACE_DAYS) return PolicyState(PMode.STALE, cur, msg = msg)
    if (days >= POLICY_WARN_DAYS) {
        val left = kotlin.math.ceil(POLICY_GRACE_DAYS - days).toInt().coerceAtLeast(1)
        return PolicyState(PMode.WARN, cur, msg = msg, daysLeft = left)
    }
    return PolicyState(PMode.OK, cur, msg = msg)
}
