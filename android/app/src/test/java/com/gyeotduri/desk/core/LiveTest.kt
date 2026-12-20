package com.gyeotduri.desk.core

import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** 실시간 연결: 응답 조각 풀기 · 알림 해석(데스크톱 test_cloud.py LiveTest 와 같은 경우). */
class LiveTest {
    private fun arr(s: String) = JSONArray(s).let { a -> (0 until a.length()).map { a.getJSONArray(it) } }
    private fun st() = LiveState(setOf(2, 4))

    @Test fun chunksSplitAnywhere() {
        val a = """[[1,[{"x":"가😀"}]]]"""
        val text = "${a.length}\n${a}14\n[[2,[\"noop\"]]]"
        val ch = LiveChunks()
        val out = ArrayList<JSONArray>()
        text.chunked(3).forEach { out += ch.feed(it) }
        assertEquals(2, out.size)
        assertEquals("가😀", out[0].getJSONArray(0).getJSONArray(1).getJSONObject(0).getString("x"))
        assertEquals("noop", out[1].getJSONArray(0).getJSONArray(1).getString(0))
    }

    @Test fun changeAfterCurrent() {
        val s = st()
        assertNull(liveEvents(arr("""[[1,[{"targetChange":{"targetChangeType":"ADD","targetIds":[2]}}]],[2,[{"targetChange":{"targetChangeType":"ADD","targetIds":[4]}}]]]"""), s))
        assertNull(liveEvents(arr("""[[3,[{"targetChange":{"targetChangeType":"CURRENT","targetIds":[2,4]}}]],[4,[{"targetChange":{"targetChangeType":"NO_CHANGE","readTime":"x"}}]]]"""), s))
        assertNull(liveEvents(arr("""[[5,["noop"]]]"""), s))
        assertEquals(LiveEvent.CHANGED, liveEvents(arr("""[[6,[{"documentChange":{"targetIds":[2]}}]]]"""), s))
        assertEquals(6L, s.aid)
    }

    @Test fun initialDocsSyncOnceWhenCurrent() {
        val s = st()
        assertNull(liveEvents(arr("""[[1,[{"documentChange":{"targetIds":[2]}}]],[2,[{"targetChange":{"targetChangeType":"CURRENT","targetIds":[2]}}]]]"""), s))
        assertEquals(LiveEvent.CHANGED, liveEvents(arr("""[[3,[{"targetChange":{"targetChangeType":"CURRENT","targetIds":[4]}}]]]"""), s))
        assertNull(liveEvents(arr("""[[4,["noop"]]]"""), s))
    }

    @Test fun errors() {
        assertEquals(LiveEvent.ERROR, liveEvents(arr("""[[1,{"__sm__":{"status":[{"error":{"code":401}}]}}]]"""), st()))
        assertEquals(LiveEvent.ERROR, liveEvents(arr("""[[1,[{"targetChange":{"targetChangeType":"REMOVE","cause":{"code":7}}}]]]"""), st()))
        assertEquals(LiveEvent.CLOSE, liveEvents(arr("""[[1,["close"]]]"""), st()))
    }

    @Test fun targets() {
        val t = liveTargets("p", "U1", "2026-12-08T00:00:00Z")
        assertEquals(listOf(2, 4, 6), t.map { it.getJSONObject("addTarget").getInt("targetId") })
        assertEquals("memos", t[2].getJSONObject("addTarget").getJSONObject("query").getJSONObject("structuredQuery").getJSONArray("from").getJSONObject(0).getString("collectionId"))
        val q = t[1].getJSONObject("addTarget").getJSONObject("query")
        assertEquals("projects/p/databases/(default)/documents/users/U1", q.getString("parent"))
        assertEquals("lunar", q.getJSONObject("structuredQuery").getJSONArray("from").getJSONObject(0).getString("collectionId"))
    }

    @Test fun docsCarried() {
        val s = st()
        liveEvents(arr("""[[1,[{"targetChange":{"targetChangeType":"CURRENT","targetIds":[2,4]}}]]]"""), s)
        val got = liveEvents(arr("""[[2,[{"documentChange":{"document":{"name":"projects/p/databases/(default)/documents/users/u/memos/m1","fields":{}},"targetIds":[6]}}]]]"""), s)
        assertEquals(LiveEvent.CHANGED, got)
        assertEquals(1, s.docs.size)
        assertEquals("memos", docCol(s.docs[0].getString("name")))
        assertEquals(false, s.noDoc)
        liveEvents(arr("""[[3,[{"documentDelete":{"document":"x"}}]]]"""), s)
        assertEquals(true, s.noDoc)
        assertEquals(null, docCol("projects/p/databases/(default)/documents/users/u/other/x"))
    }
}
