package com.gyeotduri.desk.core

import java.time.LocalDate
import java.time.YearMonth

/**
 * 한 달 캘린더 배치 — 데스크톱 renderCal 과 같은 규칙.
 * 칸 위에 일정·기간 막대·휴일 이름을 줄(lane) 단위로 얹음(막대가 여러 칸에 이어지도록).
 */
data class DayCell(val date: LocalDate, val inMonth: Boolean, val holName: String?)

/** 한 주(7칸) 안에서 같은 회차가 이어진 한 조각(c0~c1). */
class Seg(val o: Occ, val c0: Int) {
    var c1: Int = c0
    var lane: Int = 0
}

class MonthLayout(
    val ym: YearMonth,
    val rows: Int,
    val days: List<DayCell>,
    val segs: List<List<Seg>>,     // 줄(주)마다
    val need: List<IntArray>,      // 칸마다 필요한 줄 수(휴일 이름 포함)
)

fun layoutMonth(ym: YearMonth, cal: CalData, hol: Holidays): MonthLayout {
    val first = ym.atDay(1).dow
    // 6번째 줄이 전부 다음 달이면 5줄만(그만큼 칸이 커짐)
    val rows = if (first + ym.lengthOfMonth() > 35) 6 else 5
    val start = ym.atDay(1).minusDays(first.toLong())
    val days = (0 until rows * 7).map { i ->
        val d = start.plusDays(i.toLong())
        val inM = YearMonth.from(d) == ym
        DayCell(d, inM, if (inM) hol.name(d) else null)
    }
    val occs = days.map { cal.occ(it.date) }
    val allSegs = mutableListOf<List<Seg>>()
    val allNeed = mutableListOf<IntArray>()
    for (r in 0 until rows) {
        // 1) 이 주의 일정 조각
        val segs = mutableListOf<Seg>()
        val byId = HashMap<String, Seg>()
        for (c in 0 until 7) {
            for (o in occs[r * 7 + c]) {
                val s = byId[o.sid]
                if (s != null) s.c1 = c else Seg(o, c).also { byId[o.sid] = it; segs += it }
            }
        }
        // 2) 줄 배정: 휴일 이름은 그 칸 첫 줄, 기간 막대(먼저 시작·긴 것 먼저) → 하루 일정(하루 종일 먼저, 먼저 넣은 순·시간순)
        val used = Array(7) { HashSet<Int>() }
        for (c in 0 until 7) if (days[r * 7 + c].holName != null) used[c] += 0
        val multi = segs.filter { it.o.start != it.o.end }
            .sortedWith(compareBy<Seg> { it.c0 }.thenByDescending { it.c1 - it.c0 }.thenBy { made(it.o.id) })
        val single = segs.filter { it.o.start == it.o.end }
        for (s in multi + single) {
            var lane = 0
            while ((s.c0..s.c1).any { lane in used[it] }) lane++
            s.lane = lane
            for (c in s.c0..s.c1) used[c] += lane
        }
        allSegs += segs
        allNeed += IntArray(7) { c -> if (used[c].isEmpty()) 0 else used[c].max() + 1 }
    }
    return MonthLayout(ym, rows, days, allSegs, allNeed)
}

/** 그날 칸에 보이는 순서 그대로(위 줄부터)의 일정 — 날짜 창 카드도 이 순서로. */
fun dayOrder(date: LocalDate, cal: CalData, hol: Holidays): List<Occ> {
    val lay = layoutMonth(YearMonth.from(date), cal, hol)
    val i = lay.days.indexOfFirst { it.date == date }
    if (i < 0) return cal.occ(date)
    val r = i / 7
    val c = i % 7
    return lay.segs[r].filter { c in it.c0..it.c1 }.sortedBy { it.lane }.map { it.o }
}

/** 칸마다 보이는 줄 수: 다 들어가면 다, 넘치면 들어가는 만큼 + 마지막 줄 '+N'(높이 18). */
fun visibleLanes(need: Int, avail: Float, lane: Float): Int =
    if (need * lane <= avail) need else maxOf(0, ((avail - 18f) / lane).toInt())

/** 화면에 그릴 막대 한 토막. pad: 칸 안쪽 여백 쪽(이어지는 쪽은 0, 달 경계에서 이번 달 쪽은 틈까지 덮음 = -1). */
data class Piece(
    val row: Int, val c0: Int, val c1: Int, val lane: Int, val occ: Occ,
    val inMonth: Boolean, val contL: Boolean, val contR: Boolean, val bare: Boolean,
    val joinL: Boolean, val joinR: Boolean,
)

data class More(val row: Int, val col: Int, val lane: Int, val count: Int, val inMonth: Boolean)

fun pieces(lay: MonthLayout, limits: List<IntArray>): Pair<List<Piece>, List<More>> {
    val out = mutableListOf<Piece>()
    val more = mutableListOf<More>()
    for (r in 0 until lay.rows) {
        val limit = limits[r]
        val d = { c: Int -> lay.days[r * 7 + c] }
        for (s in lay.segs[r]) {
            var c = s.c0
            while (c <= s.c1) {
                if (s.lane >= limit[c]) { c++; continue }
                var e = c
                val inM = d(c).inMonth   // 이번 달 칸 / 전달·다음 달 칸은 따로(바깥 칸은 흐리게)
                while (e + 1 <= s.c1 && s.lane < limit[e + 1] && d(e + 1).inMonth == inM) e++
                val contL = d(c).date > s.o.start
                val contR = d(e).date < s.o.end
                // 같은 줄에 이번 달 부분이 보이면 바깥 달 부분은 제목 없이 막대만
                val hasIn = !inM && (s.c0..s.c1).any { d(it).inMonth && s.lane < limit[it] }
                val nbL = c > s.c0 && s.lane < limit[c - 1]
                val nbR = e < s.c1 && s.lane < limit[e + 1]
                out += Piece(r, c, e, s.lane, s.o, inM, contL, contR, hasIn, nbL, nbR)
                c = e + 1
            }
        }
        for (c in 0 until 7) {
            val hidden = lay.segs[r].count { it.c0 <= c && c <= it.c1 && it.lane >= limit[c] }
            if (hidden > 0) more += More(r, c, limit[c], hidden, d(c).inMonth)
        }
    }
    return out to more
}
