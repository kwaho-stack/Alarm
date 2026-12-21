package com.gyeotduri.desk.core

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PolicyTest {
    private val k = POLICY_KEY

    @Test fun evaluate() {
        val p = JSONObject("""{"android": {"min": "0.1.45", "ban": "0.1.40"}, "msg": "공지"}""")
        assertEquals(PMode.BAN, policyEval(p, k, "0.1.40").first)
        assertEquals(PMode.BAN, policyEval(p, k, "0.1.9").first)
        assertEquals(Triple(PMode.UPDATE, "0.1.45", "공지"), policyEval(p, k, "0.1.41"))
        assertEquals(PMode.OK, policyEval(p, k, "0.1.45").first)
        assertEquals(PMode.OK, policyEval(p, "win", "0.1.1").first)
        assertEquals(PMode.OK, policyEval(JSONObject("""{"android": {"min": "", "ban": ""}}"""), k, "0.1.1").first)
        assertEquals(PMode.OK, policyEval(null, k, "0.1.1").first)
        assertTrue(cmpVer(listOf(0, 1, 100), listOf(0, 1, 99)) > 0)
    }

    @Test fun banIsPermanent() {
        val s = PolicyStore(first = 0)
        policyReceived(s, JSONObject("""{"android": {"ban": "0.1.40"}, "msg": "보안"}"""), k, "0.1.40", 10)
        assertEquals(PolicyState(PMode.BAN, "0.1.40", msg = "보안"), policyCompute(s, k, "0.1.40", 10))
        // 설정을 풀어도 · 저장했다 다시 읽어도 금지
        policyReceived(s, JSONObject("{}"), k, "0.1.40", 20)
        val s2 = PolicyStore.parse(s.toJson())
        assertEquals(PMode.BAN, policyCompute(s2, k, "0.1.40", 20).mode)
        assertEquals(PMode.OK, policyCompute(s2, k, "0.1.41", 20).mode)
    }

    @Test fun offlineGrace() {
        val s = PolicyStore(first = 0)
        policyReceived(s, JSONObject("{}"), k, "0.1.40", 0)
        assertEquals(PMode.OK, policyCompute(s, k, "0.1.40", 3 * DAY_MS).mode)
        val w = policyCompute(s, k, "0.1.40", (4.5 * DAY_MS).toLong())
        assertEquals(PMode.WARN to 3, w.mode to w.daysLeft)
        assertEquals(PMode.STALE, policyCompute(s, k, "0.1.40", 8 * DAY_MS).mode)
        assertTrue(policyCompute(s, k, "0.1.40", 8 * DAY_MS).blocked)
        policyReceived(s, JSONObject("{}"), k, "0.1.40", 8 * DAY_MS)
        assertEquals(PMode.OK, policyCompute(s, k, "0.1.40", 8 * DAY_MS).mode)
    }
}
