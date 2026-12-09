package com.gyeotduri.desk.core

import java.time.LocalDate
import java.time.YearMonth

/**
 * 홈 화면 캘린더 위젯 그림(A안: 앱 캘린더처럼 흰 바탕 + 일정 이름 막대).
 * 안드로이드 Canvas 에 바로 묶지 않고 아래 Painter 로 그림 → 같은 코드를 PC 에서도 그려 볼 수 있음.
 * 단위는 모두 dp(그리는 쪽이 화면 밀도만큼 키움). 누르는 자리(res/layout/widget_cal.xml)와 크기를 맞춰 둠.
 */
interface Painter {
    /** 둥근 사각형. rl = 왼쪽 두 모서리, rr = 오른쪽 두 모서리 반지름. colors 가 2개 이상이면 가로 그라데이션. */
    fun rect(l: Float, t: Float, r: Float, b: Float, rl: Float, rr: Float, colors: IntArray)
    fun circle(cx: Float, cy: Float, radius: Float, color: Int)
    fun line(x0: Float, y0: Float, x1: Float, y1: Float, color: Int)
    /** baseline 기준 글자. align 0 = 왼쪽, 1 = 가운데. clipR > 0 이면 그 x 를 넘는 부분은 잘림. */
    fun text(s: String, x: Float, baseline: Float, size: Float, font: WFont, color: Int, align: Int = 0, clipR: Float = 0f)
    fun width(s: String, size: Float, font: WFont): Float
}

enum class WFont { P500, P600, P700, P800, TITLE }

object WidgetSpec {
    const val PAD_X = 10f        // 좌우 여백
    const val PAD_TOP = 14f
    const val HEAD_H = 36f       // 12월 2026 · ‹ › +
    const val BTN_SLOT = 36f     // 버튼 하나가 차지하는 폭(누르는 자리)
    const val BTN_D = 30f        // 버튼 동그라미 지름
    const val DOW_GAP = 6f
    const val DOW_H = 18f
    const val PAD_BOTTOM = 8f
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
    const val LINE = 0x0F000000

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

    // 요일
    val gl = S.PAD_X
    val gw = w - S.PAD_X * 2
    val cw = gw / 7f
    val dowBase = S.PAD_TOP + S.HEAD_H + S.DOW_GAP + 12f
    for (i in 0 until 7) {
        p.text(DAYS_KO[i], gl + cw * i + cw / 2f, dowBase, 11f, WFont.P600, when (i) { 0 -> S.SUN; 6 -> S.SAT; else -> S.FAINT }, align = 1)
    }

    // 칸
    val lay = layoutMonth(ym, cal, hol)
    val gt = S.GRID_TOP
    val gh = h - gt - S.PAD_BOTTOM
    val rh = gh / lay.rows
    // 칸에 들어가는 줄 수(마지막 막대는 아래 틈이 필요 없음): 다 들어가면 다, 넘치면 한 줄을 '+N' 에 씀
    val slots = ((rh - S.LANE_TOP - 1f + (S.LANE - S.CHIP_H)) / S.LANE).toInt().coerceAtLeast(1)
    val limits = lay.need.map { n -> IntArray(7) { c -> if (n[c] <= slots) n[c] else slots - 1 } }
    for (r in 0 until lay.rows) {
        val top = gt + rh * r
        p.line(gl, top, gl + gw, top, S.LINE)
        for (c in 0 until 7) {
            val d = lay.days[r * 7 + c]
            val cx = gl + cw * c + cw / 2f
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
                p.text(d.holName, cx, top + S.LANE_TOP + 11f, 9.5f, WFont.P600, S.SUN, align = 1, clipR = gl + cw * (c + 1))
            }
        }
    }
    val (pcs, more) = pieces(lay, limits)
    for (pc in pcs) {
        val padL = if (pc.contL || pc.joinL) 0f else S.CHIP_PAD
        val padR = if (pc.contR || pc.joinR) 0f else S.CHIP_PAD
        val x0 = gl + cw * pc.c0 + padL
        val x1 = gl + cw * (pc.c1 + 1) - padR
        val y0 = gt + rh * pc.row + S.LANE_TOP + S.LANE * pc.lane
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
        val y0 = gt + rh * m.row + S.LANE_TOP + S.LANE * m.lane
        p.text("+${m.count}", gl + cw * m.col + cw / 2f, y0 + 10.5f, 9.5f, WFont.P600, alpha(S.SOFT, if (m.inMonth) 1f else 0.45f), align = 1)
    }
}
