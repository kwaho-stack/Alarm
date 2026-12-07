package com.gyeotduri.desk.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.YearMonth

/** 데스크톱 캘린더(app.js · scheduler.py)와 같은 결과인지 확인. */
class CoreTest {
    private fun asset(name: String): String {
        val cands = listOf("src/main/assets/$name", "app/src/main/assets/$name", "../app/kr_holidays.json", "../../app/kr_holidays.json")
        val f = if (name == "kr_holidays.json") cands.drop(2).map(::File).first { it.exists() } else cands.take(2).map(::File).first { it.exists() }
        return f.readText()
    }
    private val table by lazy { LunarTable.parse(asset("lunar_months.json")) }
    private val hol by lazy { Holidays.parse(asset("kr_holidays.json")) }
    private fun d(s: String) = LocalDate.parse(s)

    @Test fun lunarMatchesDesktop() {
        assertEquals(LunarDate(2026, 10, false, 29), table.lunarOf(d("2026-12-07")))
        assertEquals(LunarDate(2026, 11, false, 3), table.lunarOf(d("2026-12-11")))
        assertEquals(LunarDate(2026, 1, false, 1), table.lunarOf(d("2026-02-17")))   // 설날
        assertNull(table.lunarOf(d("1980-01-01")))
        val ev = LunarEv("l1", "생신", "", 11, 3, true)
        assertTrue(table.hits(ev, d("2026-12-11")))
        assertFalse(table.hits(ev, d("2026-12-12")))
        assertEquals(d("2026-12-11"), table.next(11, 3, d("2026-12-01"))!!.first)
    }

    @Test fun holidaysAndDayInfo() {
        assertEquals("기독탄신일", hol.name(d("2026-12-25")))
        assertEquals(DayInfo(true, "기독탄신일"), dayInfo(d("2026-12-25"), hol))
        assertEquals(DayInfo(false, null), dayInfo(d("2026-12-07"), hol))
        assertEquals(DayInfo(true, "토요일"), dayInfo(d("2026-12-05"), hol))
        assertEquals(DayInfo(true, null, true), dayInfo(d("2026-12-07"), hol, mapOf(d("2026-12-07") to true)))
    }

    @Test fun repeatAndSpan() {
        val ev = mapOf(
            d("2026-11-30") to listOf(Ev("a3", "주간 업무회의", time = "10:00", repeat = "weekly", days = listOf(1))),
            d("2026-12-08") to listOf(Ev("a5", "연말정산 교육", color = "blue", end = "2026-12-10")),
            d("2026-01-31") to listOf(Ev("m", "월말", repeat = "monthly")),
        )
        val cal = CalData(ev, emptyList(), table)
        assertEquals(listOf("주간 업무회의"), cal.occ(d("2026-12-07")).map { it.title })
        assertTrue(cal.occ(d("2026-12-08")).isEmpty().not())
        val o = cal.occ(d("2026-12-09")).single()
        assertEquals(d("2026-12-08"), o.start); assertEquals(d("2026-12-10"), o.end)
        assertTrue(cal.occ(d("2026-12-11")).isEmpty())
        assertTrue(cal.occ(d("2026-02-28")).isEmpty())          // 31일 없는 달은 건너뜀(데스크톱과 같음)
        assertEquals("월말", cal.occ(d("2026-03-31")).single().title)
        assertEquals("매주 월", ruleText(d("2026-11-30"), ev[d("2026-11-30")]!![0]))
        assertEquals("12월 8일 ~ 10일", ruleText(d("2026-12-08"), ev[d("2026-12-08")]!![0]))
    }

    @Test fun monthLayoutLanes() {
        val ev = mapOf(
            d("2026-12-07") to listOf(Ev("mk0000001aaa", "택배 반품", "amber"), Ev("mk0000002aaa", "치과", "pink", time = "18:30")),
            d("2026-11-30") to listOf(Ev("mk0000000aaa", "주간 업무회의", time = "10:00", repeat = "weekly", days = listOf(1))),
            d("2026-12-11") to listOf(Ev("mk0000003aaa", "세종 출장", "teal", end = "2026-12-14")),
        )
        val lay = layoutMonth(YearMonth.of(2026, 12), CalData(ev, listOf(LunarEv("l1", "할머니 생신", "red", 11, 3)), table), hol)
        assertEquals(5, lay.rows)
        assertEquals(d("2026-11-29"), lay.days[0].date)
        // 둘째 주: 12/7 = 택배 반품(하루 종일) 0줄, 주간 업무회의 10:00 1줄, 치과 18:30 2줄
        val w2 = lay.segs[1].associate { it.o.title to it.lane }
        assertEquals(0, w2["택배 반품"]); assertEquals(1, w2["주간 업무회의"]); assertEquals(2, w2["치과"])
        // 세종 출장: 11~12(둘째 주) 막대가 먼저 0줄, 할머니 생신(음력 11.3 = 12/11)은 1줄
        assertEquals(0, w2["세종 출장"]); assertEquals(1, w2["할머니 생신"])
        // 성탄절 칸(넷째 주 금요일)은 휴일 이름이 0줄을 차지
        assertEquals(1, lay.need[3][5])
        val (ps, more) = pieces(lay, lay.need.map { n -> IntArray(7) { c -> visibleLanes(n[c], 200f, 24f) } })
        val sejong = ps.filter { it.occ.title == "세종 출장" }
        assertEquals(2, sejong.size)                                // 주가 바뀌면 두 토막
        assertTrue(sejong[0].contR); assertTrue(sejong[1].contL)
        assertTrue(more.isEmpty())
        // 칸이 낮으면 '+N'
        val (_, more2) = pieces(lay, lay.need.map { n -> IntArray(7) { c -> visibleLanes(n[c], 60f, 24f) } })
        assertEquals(2, more2.first { it.row == 1 && it.col == 1 }.count)
    }

    @Test fun overtimeAndSlots() {
        val ot = otCapacity(d("2026-12-07"))
        assertEquals(92, ot.hours); assertEquals(2, ot.excluded); assertEquals(31, ot.lastDay)
        val info = { day: LocalDate -> dayInfo(day, hol) }
        assertEquals(LocalDateTime.parse("2026-12-07T18:05"), nextSlot(5, LocalDateTime.parse("2026-12-07T09:00"), info))
        assertEquals(LocalDateTime.parse("2026-12-05T10:05"), nextSlot(5, LocalDateTime.parse("2026-12-05T09:30"), info))  // 토요일은 매 시
        assertEquals("오늘 18:05", slotText(LocalDateTime.parse("2026-12-07T18:05"), LocalDateTime.parse("2026-12-07T09:00")))
    }

    @Test fun jsonRoundtripAndClean() {
        val txt = """{"2026-12-07":[{"id":"a","title":"  치과  ","color":"nope","time":"25:00","alarm":true,"before":7}],"bad":[]}"""
        val ev = eventsFromJson(txt)
        val e = ev[d("2026-12-07")]!!.single()
        assertEquals("치과", e.title); assertEquals("", e.color); assertEquals("", e.time); assertFalse(e.alarm); assertEquals(0, e.before)
        assertEquals(ev, eventsFromJson(eventsToJson(ev)))
        val lun = listOf(LunarEv("l", "제사", "red", 3, 15, false, 2027))
        assertEquals(lun, lunarFromJson(lunarToJson(lun)))
        assertEquals(12, newId().length)
        assertTrue(made(newId()) > 0)
    }

    @Test fun timeInput() {
        assertEquals("09:00", normalizeTime("9")); assertEquals("09:30", normalizeTime("930"))
        assertEquals("14:30", normalizeTime("14:30")); assertEquals("", normalizeTime(""))
        assertNull(normalizeTime("2460")); assertNull(normalizeTime("12345"))
        assertEquals("14:30", timeDraft("1430")); assertEquals("9:30", timeDraft("930")); assertEquals("14", timeDraft("14"))
    }
}
