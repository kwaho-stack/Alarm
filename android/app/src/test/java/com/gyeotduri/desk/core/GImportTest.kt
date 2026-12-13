package com.gyeotduri.desk.core

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneId

/** 구글 일정 → 곁두리 일정 변환이 PC(app/gcal.py) · 웹(web/gimport.js)과 같은지. */
class GImportTest {
    private val seoul = ZoneId.of("Asia/Seoul")

    private fun check(json: String, base: String, title: String, color: String, time: String, etime: String, end: String,
                      repeat: String, days: List<Int>, alarm: Boolean, before: Int, ok: Boolean) {
        val it = GImport.fromGoogle(JSONObject(json), seoul)!!
        val e = it.ev
        assertEquals(json, listOf(base, title, color, time, etime, end, repeat, days, alarm, before, ok),
            listOf(it.base.toString(), e.title, e.color, e.time, e.etime, e.end, e.repeat, e.days, e.alarm, e.before, it.ok))
        assertEquals(GImport.appId(it.gid), e.id)
        assertEquals(e, cleanEvent(it.base, e))   // 저장할 때 바뀌지 않음
    }

    @Test fun convertSameAsDesktop() {
        check("{\"summary\": \" 회의 \", \"colorId\": \"9\", \"start\": {\"dateTime\": \"2025-03-04T07:00:00+09:00\"}, \"end\": {\"dateTime\": \"2025-03-04T08:30:00+09:00\"}, \"reminders\": {\"useDefault\": false, \"overrides\": [{\"method\": \"popup\", \"minutes\": 12}]}, \"id\": \"id0\"}", "2025-03-04", "회의", "blue", "07:00", "08:30", "", "", listOf(), true, 10, true)
        check("{\"summary\": \"여행\", \"start\": {\"date\": \"2025-03-04\"}, \"end\": {\"date\": \"2025-03-07\"}, \"id\": \"id1\"}", "2025-03-04", "여행", "", "", "", "2025-03-06", "", listOf(), false, 0, true)
        check("{\"summary\": \"밤샘\", \"start\": {\"dateTime\": \"2025-03-04T22:00:00+09:00\"}, \"end\": {\"dateTime\": \"2025-03-05T00:00:00+09:00\"}, \"id\": \"id2\"}", "2025-03-04", "밤샘", "", "22:00", "23:59", "", "", listOf(), false, 0, true)
        check("{\"summary\": \"출장\", \"start\": {\"dateTime\": \"2025-03-04T09:00:00+09:00\"}, \"end\": {\"dateTime\": \"2025-03-06T18:00:00+09:00\"}, \"id\": \"id3\"}", "2025-03-04", "출장", "", "09:00", "18:00", "2025-03-06", "", listOf(), false, 0, true)
        check("{\"summary\": \"\", \"start\": {\"dateTime\": \"2025-03-04T01:00:00Z\"}, \"end\": {\"dateTime\": \"2025-03-04T02:00:00Z\"}, \"recurrence\": [\"RRULE:FREQ=WEEKLY;BYDAY=TU,TH\"], \"id\": \"id4\"}", "2025-03-04", "(제목 없음)", "", "10:00", "11:00", "", "weekly", listOf(2,4), false, 0, true)
        check("{\"summary\": \"매달\", \"start\": {\"date\": \"2025-03-04\"}, \"end\": {\"date\": \"2025-03-05\"}, \"recurrence\": [\"RRULE:FREQ=MONTHLY;BYMONTHDAY=4\"], \"id\": \"id5\"}", "2025-03-04", "매달", "", "", "", "", "monthly", listOf(), false, 0, true)
        check("{\"summary\": \"격주\", \"start\": {\"date\": \"2025-03-04\"}, \"end\": {\"date\": \"2025-03-05\"}, \"recurrence\": [\"RRULE:FREQ=WEEKLY;INTERVAL=2\"], \"id\": \"id6\"}", "2025-03-04", "격주", "", "", "", "", "", listOf(), false, 0, false)
        check("{\"summary\": \"매일\", \"start\": {\"date\": \"2025-03-04\"}, \"end\": {\"date\": \"2025-03-05\"}, \"recurrence\": [\"RRULE:FREQ=DAILY\"], \"id\": \"id7\"}", "2025-03-04", "매일", "", "", "", "", "weekly", listOf(0,1,2,3,4,5,6), false, 0, true)
        check("{\"summary\": \"생일\", \"start\": {\"date\": \"2025-03-04\"}, \"end\": {\"date\": \"2025-03-05\"}, \"recurrence\": [\"RRULE:FREQ=YEARLY;BYMONTH=3;BYMONTHDAY=4\"], \"id\": \"id8\"}", "2025-03-04", "생일", "", "", "", "", "yearly", listOf(), false, 0, true)
        check("{\"summary\": \"x\", \"start\": {\"dateTime\": \"2025-03-04T07:00:00+09:00\"}, \"id\": \"id9\"}", "2025-03-04", "x", "", "07:00", "", "", "", listOf(), false, 0, true)
    }

    @Test fun ids() {
        assertEquals("g6367c48dd193d56e", GImport.appId("abc123"))
        assertTrue(GImport.oldCopy("gdkcl"))
        assertTrue(GImport.oldCopy("gdkdllj6u1pf8mm2oj3"))
        assertFalse(GImport.oldCopy("abcdef"))
    }
}
