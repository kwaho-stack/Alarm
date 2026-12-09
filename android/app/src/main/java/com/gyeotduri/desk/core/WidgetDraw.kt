package com.gyeotduri.desk.core

import java.time.LocalDate
import java.time.YearMonth

/**
 * 홈 화면 캘린더 위젯 그림(A안: 앱 캘린더처럼 흰 바탕 + 일정 이름 막대).
 * 안드로이드 Canvas 에 바로 묶지 않고 아래 Painter 로 그림 → 같은 코드를 PC 에서도 그려 볼 수 있음.
 * 단위는 모두 dp(그리는 쪽이 화면 밀도만큼 키움). 누르는 자리(res/layout/widget_cal.xml)와 크기를 맞춰 둠.
 */
interface Painter {
    /** 둥근 사각형(모서리마다 반지름: 왼위 · 오위 · 오아래 · 왼아래). colors 가 2개 이상이면 가로 그라데이션. */
    fun rect(l: Float, t: Float, r: Float, b: Float, tl: Float, tr: Float, br: Float, bl: Float, colors: IntArray)
    fun rect(l: Float, t: Float, r: Float, b: Float, rl: Float, rr: Float, colors: IntArray) = rect(l, t, r, b, rl, rr, rr, rl, colors)
    fun circle(cx: Float, cy: Float, radius: Float, color: Int)
    fun line(x0: Float, y0: Float, x1: Float, y1: Float, color: Int)
    /** baseline 기준 글자. align 0 = 왼쪽, 1 = 가운데. clipR > 0 이면 그 x 를 넘는 부분은 잘림. */
    fun text(s: String, x: Float, baseline: Float, size: Float, font: WFont, color: Int, align: Int = 0, clipR: Float = 0f)
    fun width(s: String, size: Float, font: WFont): Float
}

enum class WFont { P500, P600, P700, P800, TITLE }

object WidgetSpec {
    const val PAD_X = 10f        // 머리 좌우 여백
    const val GAP = 1f           // 칸 사이 = 위젯 좌우·아래 여백(앱 캘린더와 같음)
    const val CELL_R = 8f        // 칸 모서리(바깥 모서리 칸은 위젯 모서리에 맞춰 둥글게)
    const val PAD_TOP = 14f
    const val HEAD_H = 36f       // 12월 2026 · ‹ › +
    const val BTN_SLOT = 36f     // 버튼 하나가 차지하는 폭(누르는 자리)
    const val BTN_D = 30f        // 버튼 동그라미 지름
    const val DOW_GAP = 6f
    const val DOW_H = 18f
    const val PAD_BOTTOM = GAP
    const val GRID_TOP = PAD_TOP + HEAD_H + DOW_GAP + DOW_H
    const val RADIUS = 24f

    const val LANE_TOP = 25f     // 줄 위에서 첫 막대까지
    const val LANE = 17f         // 막대 15 + 틈 2
    const val CHIP_H = 15f
    const val CHIP_PAD = 2f

    const val BG = 0xFFFFFFFF.toInt()
    const val INK = 0xFF171717.toInt()
    const val SOFT = 0x9C37383C.toInt()
    const val FAINT = 0x4737383C.toInt()
    const val SURFACE2 = 0xFFF4F4F5.toInt()
    const val ACCENT = 0xFF8B6DFF.toInt()
    const val SUN = 0xFFE5647A.toInt()
    const val SAT = 0xFF5B7FF0.toInt()
    const val CELL = 0xFFF7F7FA.toInt()
    const val CELL_OUT = 0xFFFBFBFC.toInt()

    /** 일정 색(앱 Theme.evColor 와 같음): 바탕들, 글씨. */
    fun colors(name: String): Pair<IntArray, Int> = when (name) {
        "green" -> intArrayOf(0xFFD6F0E4.toInt()) to 0xFF1F9D63.toInt()
        "amber" -> intArrayOf(0xFFFCEAD2.toInt()) to 0xFFD9822B.toInt()
        "blue" -> intArrayOf(0xFFDBE5FD.toInt()) to 0xFF4A6FE3.toInt()
        "red" -> intArrayOf(0xFFFBE0E4.toInt()) to 0xFFE0566E.toInt()
        "pink" -> intArrayOf(0xFFF8DBED.toInt()) to 0xFFCC4A97.toInt()
        "teal" -> intArrayOf(0xFFD1ECEB.toInt()) to 0xFF138A84.toInt()
        "prism" -> intArrayOf(0xFFFDD9DC.toInt(), 0xFFFCE8C8.toInt(), 0xFFD3EFDD.toInt(), 0xFFD6E2FD.toInt(), 0xFFE6DBFE.toInt()) to 0xFF6650D8.toInt()
        else -> intArrayOf(0xFFE6DFFE.toInt()) to 0xFF7857F5.toInt()
    }

    /** 그 달 칸 줄 수(5 또는 6) — 누르는 자리 줄 수를 맞출 때. */
    fun rows(ym: YearMonth) = if (ym.atDay(1).dow + ym.lengthOfMonth() > 35) 6 else 5
}

private fun alpha(c: Int, a: Float): Int = (((c ushr 24) * a).toInt().coerceIn(0, 255) shl 24) or (c and 0xFFFFFF)

/** w × h(dp) 크기 위젯 한 장 그리기. */
fun drawCalWidget(p: Painter, w: Float, h: Float, ym: YearMonth, cal: CalData, hol: Holidays, today: LocalDate) {
    val S = WidgetSpec
    p.rect(0f, 0f, w, h, S.RADIUS, S.RADIUS, intArrayOf(S.BG))

    // 머리: 12월 2026            ‹ › +
    val base = S.PAD_TOP + 26f
    val mx = S.PAD_X + 6f
    val month = "${ym.monthValue}월"
    p.text(month, mx, base, 24f, WFont.TITLE, S.INK)
    p.text("${ym.year}", mx + p.width(month, 24f, WFont.TITLE) + 6f, base - 1f, 13f, WFont.P600, S.SOFT)
    val cy = S.PAD_TOP + S.HEAD_H / 2f
    val r0 = w - S.PAD_X
    listOf("‹", "›", "+").forEachIndexed { i, g ->
        val cx = r0 - S.BTN_SLOT * (2 - i) - S.BTN_SLOT / 2f
        val add = g == "+"
        p.circle(cx, cy, S.BTN_D / 2f, if (add) S.ACCENT else S.SURFACE2)
        if (add) {
            p.rect(cx - 6.5f, cy - 1f, cx + 6.5f, cy + 1f, 1f, 1f, intArrayOf(S.BG))
            p.rect(cx - 1f, cy - 6.5f, cx + 1f, cy + 6.5f, 1f, 1f, intArrayOf(S.BG))
        } else {
            // 꺾쇠 ‹ ›(선 두 개)
            val d = if (g == "‹") -1f else 1f
            p.line(cx - 2.5f * d, cy - 5f, cx + 2.5f * d, cy, 0xFF55555C.toInt())
            p.line(cx + 2.5f * d, cy, cx - 2.5f * d, cy + 5f, 0xFF55555C.toInt())
        }
    }

    // 칸 자리: 좌우·아래는 칸 사이 간격만 남기고 꽉 채움
    val gl = S.GAP
    val cw = (w - S.GAP * 8) / 7f
    fun cx0(c: Int) = gl + (cw + S.GAP) * c
    // 요일
    val dowBase = S.PAD_TOP + S.HEAD_H + S.DOW_GAP + 12f
    for (i in 0 until 7) {
        p.text(DAYS_KO[i], cx0(i) + cw / 2f, dowBase, 11f, WFont.P600, when (i) { 0 -> S.SUN; 6 -> S.SAT; else -> S.FAINT }, align = 1)
    }

    // 칸
    val lay = layoutMonth(ym, cal, hol)
    val gt = S.GRID_TOP
    val gh = h - gt - S.PAD_BOTTOM
    val rh = (gh - S.GAP * (lay.rows - 1)) / lay.rows
    fun ry0(r: Int) = gt + (rh + S.GAP) * r
    // 칸에 들어가는 줄 수(마지막 막대는 아래 틈이 필요 없음): 다 들어가면 다, 넘치면 한 줄을 '+N' 에 씀
    val slots = ((rh - S.LANE_TOP - 1f + (S.LANE - S.CHIP_H)) / S.LANE).toInt().coerceAtLeast(1)
    val limits = lay.need.map { n -> IntArray(7) { c -> if (n[c] <= slots) n[c] else slots - 1 } }
    for (r in 0 until lay.rows) {
        val top = ry0(r)
        val last = r == lay.rows - 1
        val outer = S.RADIUS - S.GAP
        for (c in 0 until 7) {
            val d = lay.days[r * 7 + c]
            val x = cx0(c)
            p.rect(x, top, x + cw, top + rh, S.CELL_R, S.CELL_R,
                if (last && c == 6) outer else S.CELL_R, if (last && c == 0) outer else S.CELL_R,
                intArrayOf(if (d.inMonth) S.CELL else S.CELL_OUT))
            val cx = x + cw / 2f
            val isToday = d.date == today
            var col = when {
                c == 0 || d.holName != null -> S.SUN
                c == 6 -> S.SAT
                else -> S.INK
            }
            if (!d.inMonth) col = alpha(col, 0.28f)
            if (isToday) {
                p.circle(cx, top + 14f, 11f, S.ACCENT)
                col = S.BG
            }
            p.text("${d.date.dayOfMonth}", cx, top + 18.5f, 13f, WFont.P600, col, align = 1)
            // 휴일 이름(첫 줄)
            if (d.holName != null && limits[r][c] > 0) {
                p.text(d.holName, cx, top + S.LANE_TOP + 11f, 9.5f, WFont.P600, S.SUN, align = 1, clipR = x + cw)
            }
        }
    }
    val (pcs, more) = pieces(lay, limits)
    for (pc in pcs) {
        // 이어지는 쪽은 칸 사이 틈까지 덮음(앱 캘린더와 같음)
        val padL = when { pc.joinL && pc.inMonth -> -S.GAP; pc.joinL || pc.contL -> 0f; else -> S.CHIP_PAD }
        val padR = when { pc.joinR && pc.inMonth -> -S.GAP; pc.joinR || pc.contR -> 0f; else -> S.CHIP_PAD }
        val x0 = cx0(pc.c0) + padL
        val x1 = cx0(pc.c1) + cw - padR
        val y0 = ry0(pc.row) + S.LANE_TOP + S.LANE * pc.lane
        val (bgs, fg) = S.colors(pc.occ.color)
        val a = if (pc.inMonth) 1f else 0.45f
        p.rect(x0, y0, x1, y0 + S.CHIP_H, if (pc.contL) 0f else 4f, if (pc.contR) 0f else 4f, IntArray(bgs.size) { alpha(bgs[it], a) })
        if (pc.bare) continue
        var tx = x0 + 3f
        val fgA = alpha(fg, a)
        if (pc.occ.isLunar) {
            p.text("음", tx, y0 + 11f, 8f, WFont.P800, alpha(fg, a * 0.6f), clipR = x1 - 1f)
            tx += p.width("음", 8f, WFont.P800) + 1.5f
        } else if (pc.occ.time.isNotEmpty()) {
            p.circle(tx + 2f, y0 + S.CHIP_H / 2f, 2f, fgA)
            tx += 5.5f
        }
        p.text(pc.occ.title, tx, y0 + 11f, 10f, WFont.P600, fgA, clipR = x1 - 1f)
    }
    for (m in more) {
        val y0 = ry0(m.row) + S.LANE_TOP + S.LANE * m.lane
        p.text("+${m.count}", cx0(m.col) + cw / 2f, y0 + 10.5f, 9.5f, WFont.P600, alpha(S.SOFT, if (m.inMonth) 1f else 0.45f), align = 1)
    }
}
