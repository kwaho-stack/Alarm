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
        // 윈도우 프로그램과 같은 짧은 이름 · 노동절은 휴일 아님
        assertEquals("성탄절", hol.name(d("2026-12-25")))
        assertEquals(DayInfo(true, "성탄절"), dayInfo(d("2026-12-25"), hol))
        assertNull(hol.name(d("2026-05-01")))
        assertEquals(DayInfo(false, null), dayInfo(d("2026-05-01"), hol))
        assertEquals("대체공휴일", shortHoliday("삼일절 대체 휴일"))
        assertEquals("설날 연휴", shortHoliday("설날 다음날"))
        assertEquals("신정", shortHoliday("신정연휴"))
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

    @Test fun syncRules() {
        val d = LocalDate.of(2026, 12, 8)
        val ev = mapOf(d to listOf(Ev("aaaaaaaaaaaa", "회의", time = "10:00", repeat = "weekly", days = listOf(2), alarm = true, before = 10)))
        val lun = listOf(LunarEv("llllllllllll", "생신", "red", 11, 3))
        // 정규 JSON 은 키 정렬 · 같은 내용이면 같은 문자열
        val c = canonEvent(d, ev[d]!![0])!!
        assertEquals("{\"alarm\":true,\"base\":\"2026-12-08\",\"before\":10,\"color\":\"\",\"days\":[2],\"end\":\"\",\"repeat\":\"weekly\",\"time\":\"10:00\",\"title\":\"회의\"}", canonJson(c))
        // 처음: 둘 다 올림
        val st = SyncState("u1", null, linkedMapOf())
        val e1 = flatEvents(ev); val l1 = flatLunar(lun)
        val w1 = pendingWrites(e1, l1, st)
        assertEquals(setOf("events|aaaaaaaaaaaa", "lunar|llllllllllll"), w1.map { it.first }.toSet())
        assertTrue(pendingWrites(e1, l1, st).isEmpty())   // 다시 하면 올릴 것 없음
        // 서버에서 받은 새 일정 + 지운 음력 일정
        val newDoc = remoteDoc("events", org.json.JSONObject().put("name", "x/bbbbbbbbbbbb").put("fields", org.json.JSONObject()
            .put("base", fsEnc("2026-12-09")).put("title", fsEnc("출장")).put("days", fsEnc(listOf<Int>()))
            .put("before", fsEnc(0)).put("alarm", fsEnc(false)).put("updatedAt", org.json.JSONObject().put("timestampValue", "2026-12-08T01:02:03.456789Z"))))
        val delDoc = RemoteDoc("lunar", "llllllllllll", mapOf("deleted" to true), "2026-12-08T01:00:00Z")
        assertTrue(applyRemote(listOf(newDoc, delDoc), e1, l1, st))
        assertEquals("출장", unflatEvents(e1)[LocalDate.of(2026, 12, 9)]!![0].title)
        assertTrue(unflatLunar(l1).isEmpty())
        assertEquals("2026-12-08T01:02:03.456789Z", st.last)
        assertTrue(pendingWrites(e1, l1, st).isEmpty())   // 받은 것은 다시 올리지 않음
        // 이 기기에서 지우면 deleted 로 올림
        e1.remove("aaaaaaaaaaaa")
        assertEquals(listOf("events|aaaaaaaaaaaa" to null), pendingWrites(e1, l1, st))
        // 기록 저장 · 불러오기
        val again = SyncState.parse(st.toJson(), "u1")
        assertEquals(st.synced, again.synced); assertEquals(st.last, again.last)
        assertTrue(SyncState.parse(st.toJson(), "other").synced.isEmpty())
        // Firestore 값 변환
        assertEquals(listOf(1L, 2L), fsDec(fsEnc(listOf(1, 2))))
        assertEquals(true, fsDec(fsEnc(true))); assertEquals("가", fsDec(fsEnc("가")))
    }

    @Test fun moveByDrag() {
        val d = { s: String -> LocalDate.parse(s) }
        // 기간 일정: 시작 · 끝 같이 밀림
        val (b1, e1) = moveEvent(d("2026-12-08"), Ev("a", "교육", end = "2026-12-10"), 3)
        assertEquals(d("2026-12-11"), b1); assertEquals("2026-12-13", e1.end)
        // 매주 월·수 → 이틀 뒤면 수·금, 앞으로 하루면 일·화
        assertEquals(listOf(3, 5), moveEvent(d("2026-11-30"), Ev("b", "회의", repeat = "weekly", days = listOf(1, 3)), 2).second.days)
        assertEquals(listOf(0, 2), moveEvent(d("2026-11-30"), Ev("b", "회의", repeat = "weekly", days = listOf(1, 3)), -1).second.days)
        // 하루 일정은 날만
        val (b3, e3) = moveEvent(d("2026-12-31"), Ev("c", "종무식", time = "10:00"), 2)
        assertEquals(d("2027-01-02"), b3); assertEquals("", e3.end); assertEquals("10:00", e3.time)
    }

    @Test fun memos() {
        val raw = listOf(
            Memo("a", "가\n나", "x".repeat(30000), 3, -1), Memo("a", "중복"), Memo("b", " ", "\n"), Memo("", "id 없음"),
        )
        val c = cleanMemos(raw)
        assertEquals(1, c.size)
        assertEquals("가 나", c[0].title); assertEquals(NOTE_BODY, c[0].body.length); assertEquals(0L, c[0].at)
        // 데스크톱과 같은 memos.json
        val j = memosToJson(listOf(Memo("m1", "회의", "1. 예산\n2. 인사", 0, 5)))
        assertEquals(listOf(Memo("m1", "회의", "1. 예산\n2. 인사", 0, 5)), memosFromJson(j))
        assertEquals(emptyList<Memo>(), memosFromJson("{\"x\":1}"))
        // 이름 · 미리보기
        assertEquals("내선번호", memoName(Memo("c", "", "\n내선번호\n총무 1234\n회계 2345")))
        assertEquals("총무 1234  회계 2345", memoPreview(Memo("c", "", "\n내선번호\n총무 1234\n회계 2345")))
        assertEquals("추가 내용 없음", memoPreview(Memo("d", "제목만")))
        // 동기화: 받기 · 올리기
        val st = SyncState("u1", null, linkedMapOf())
        val mem = flatMemos(listOf(Memo("m1", "회의", "본문", 0, 5)))
        val w = pendingWrites(emptyMap(), emptyMap(), st, mem)
        assertEquals(listOf("memos|m1"), w.map { it.first })
        val doc = RemoteDoc("memos", "m2", mapOf("title" to "", "body" to "폰", "pin" to 7L, "at" to 9L, "updatedAt" to "2026-12-20T00:00:00Z"), "2026-12-20T00:00:00Z")
        assertTrue(applyRemote(listOf(doc), linkedMapOf(), linkedMapOf(), st, mem))
        assertEquals(Memo("m2", "", "폰", 7, 9), unflatMemos(mem).first { it.id == "m2" })
        assertTrue(pendingWrites(emptyMap(), emptyMap(), st, mem).isEmpty())
        st.seen["memos"] = 4
        assertEquals(4L, SyncState.parse(st.toJson(), "u1").seen["memos"])
    }

    @Test fun memoWhenAndBullets() {
        val z = java.time.ZoneId.of("Asia/Seoul")
        val now = java.time.ZonedDateTime.of(2026, 12, 20, 15, 0, 0, 0, z).toInstant().toEpochMilli()
        val h = 3600_000L
        assertEquals("오후 2:00", memoShortWhen(now - h, now, z))
        assertEquals("어제", memoShortWhen(now - 24 * h, now, z))
        assertEquals("12.1", memoShortWhen(now - 19 * 24 * h, now, z))
        assertEquals("12월 20일 (일) 오후 3:00", memoLongWhen(now, now, z))
        assertEquals("오늘", memoGroup(Memo("a", "x", at = now - h), now, z))
        assertEquals("지난 7일", memoGroup(Memo("a", "x", at = now - 3 * 24 * h), now, z))
        assertEquals("고정됨", memoGroup(Memo("a", "x", pin = 1, at = 0), now, z))
        assertEquals("- 가\n- " to 6, bulletContinue("- 가", "- 가\n", 4))
        assertEquals("1. 가\n2. " to 8, bulletContinue("1. 가", "1. 가\n", 5))
        assertEquals("가\n" to 2, bulletContinue("가\n- ", "가\n- \n", 5))
        assertEquals(null, bulletContinue("가", "가\n", 2))
        assertEquals(listOf("b", "c", "a"), memoSorted(listOf(Memo("a", "x", at = 1), Memo("b", "x", pin = 5, at = 0), Memo("c", "x", at = 9))).map { it.id })
        assertTrue(memoMatch(Memo("a", "Budget", "예산"), "budget")); assertTrue(!memoMatch(Memo("a", "x", "y"), "z"))
    }
}
