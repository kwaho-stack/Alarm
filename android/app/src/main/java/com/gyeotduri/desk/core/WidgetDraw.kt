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
    /** width = 선 굵기(dp). */
    fun line(x0: Float, y0: Float, x1: Float, y1: Float, color: Int, width: Float = 0.9f)
    /** baseline 기준 글자. align 0 = 왼쪽, 1 = 가운데. clipR > 0 이면 그 x 를 넘는 부분은 잘림. */
    fun text(s: String, x: Float, baseline: Float, size: Float, font: WFont, color: Int, align: Int = 0, clipR: Float = 0f)
    fun width(s: String, size: Float, font: WFont): Float
}

enum class WFont { P500, P600, P700, P800, TITLE }

object WidgetSpec {
    const val PAD_X = 10f        // 좌우 여백
    const val PAD_TOP = 8f
    const val HEAD_H = 27f       // 2026년 12월 · 오른쪽 ‹ ›(꺾쇠만)
    const val BTN_SLOT = 30f     // ‹ › 하나가 차지하는 폭(누르는 자리)
    const val DOW_GAP = 6f
    const val DOW_H = 19f
    const val PAD_BOTTOM = 8f
    const val GRID_TOP = PAD_TOP + HEAD_H + DOW_GAP + DOW_H
    const val RADIUS = 24f

    const val LANE_TOP = 22f     // 줄 위에서 첫 막대까지
    const val LANE = 14.5f       // 막대 13 + 틈 1.5
    const val CHIP_H = 13f
    const val CHIP_PAD = 1f

    const val BG = 0xFFFFFFFF.toInt()
    const val INK = 0xFF171717.toInt()
    const val SOFT = 0x9C37383C.toInt()
    const val FAINT = 0x4737383C.toInt()
    const val SURFACE2 = 0xFFF4F4F5.toInt()
    const val ACCENT = 0xFF8B6DFF.toInt()
    const val SUN = 0xFFE5647A.toInt()
    const val SAT = 0xFF5B7FF0.toInt()
    const val CHEV = 0xFF55555C.toInt()   // ‹ › 꺾쇠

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

/** c 를 to 쪽으로 t 만큼 섞기(불투명 색). */
private fun mixRgb(c: Int, to: Int, t: Float): Int {
    fun ch(x: Int, sh: Int) = (x shr sh) and 0xFF
    fun m(sh: Int) = (ch(c, sh) + (ch(to, sh) - ch(c, sh)) * t).toInt().coerceIn(0, 255)
    return (0xFF shl 24) or (m(16) shl 16) or (m(8) shl 8) or m(0)
}
/** 여러 날 막대 바탕(흰색 쪽으로 35%) · 글씨(검정 쪽으로 18%) — 앱 캘린더와 같음. */
fun barBg(c: Int): Int = mixRgb(c, 0xFFFFFFFF.toInt(), 0.35f)
fun barFg(c: Int): Int = mixRgb(c, 0xFF000000.toInt(), 0.18f)

private fun alpha(c: Int, a: Float): Int = (((c ushr 24) * a).toInt().coerceIn(0, 255) shl 24) or (c and 0xFFFFFF)

/** w × h(dp) 크기 위젯 한 장 그리기. */
fun drawCalWidget(p: Painter, w: Float, h: Float, ym: YearMonth, cal: CalData, hol: Holidays, today: LocalDate) {
    val S = WidgetSpec
    p.rect(0f, 0f, w, h, S.RADIUS, S.RADIUS, intArrayOf(S.BG))

    // 머리: 2026년 12월(앱 캘린더 화면과 같은 꼴) · 오른쪽 ‹ ›(바탕 없이 꺾쇠만)
    val mx = S.PAD_X + 6f
    p.text("${ym.year}년 ${ym.monthValue}월", mx, S.PAD_TOP + 20.4f, 19.5f, WFont.P700, S.INK)
    val by = S.PAD_TOP + 13.4f
    val r0 = w - S.PAD_X
    listOf(-1f, 1f).forEachIndexed { i, d ->   // -1 = ‹, 1 = ›
        val bx = r0 - S.BTN_SLOT * (1 - i) - S.BTN_SLOT / 2f
        p.line(bx - 2.25f * d, by - 4.5f, bx + 2.25f * d, by, S.CHEV)
        p.line(bx + 2.25f * d, by, bx - 2.25f * d, by + 4.5f, S.CHEV)
    }

    // 요일
    val gl = S.PAD_X
    val gw = w - S.PAD_X * 2
    val cw = gw / 7f
    val dowBase = S.PAD_TOP + S.HEAD_H + S.DOW_GAP + 13f
    for (i in 0 until 7) {
        p.text(DAYS_KO[i], gl + cw * i + cw / 2f, dowBase, 10f, WFont.P600, when (i) { 0 -> S.SUN; 6 -> S.SAT; else -> S.FAINT }, align = 1)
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
                p.circle(cx, top + 12.3f, 9.6f, S.ACCENT)
                col = S.BG
            }
            p.text("${d.date.dayOfMonth}", cx, top + 16.2f, 11.2f, WFont.P600, col, align = 1)
            // 휴일 이름(첫 줄)
            if (d.holName != null && limits[r][c] > 0) {
                p.text(d.holName, cx, top + S.LANE_TOP + 9.4f, 8.5f, WFont.P600, S.SUN, align = 1, clipR = gl + cw * (c + 1))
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
        val (bgs0, fg0) = S.colors(pc.occ.color)
        // 여러 날 막대: 바탕은 더 연하게 · 글씨는 한 단계 진하게(하루짜리 칩 색은 그대로)
        val long = pc.c1 > pc.c0 || pc.contL || pc.contR
        val bgs = if (long) IntArray(bgs0.size) { barBg(bgs0[it]) } else bgs0
        val fg = if (long) barFg(fg0) else fg0
        val a = if (pc.inMonth) 1f else 0.45f
        p.rect(x0, y0, x1, y0 + S.CHIP_H, if (pc.contL) 0f else 4f, if (pc.contR) 0f else 4f, IntArray(bgs.size) { alpha(bgs[it], a) })
        if (pc.bare) continue
        val fgA = alpha(fg, a)
        val lead = when {
            pc.occ.isLunar -> MOON_SIZE + 1.5f
            pc.occ.time.isNotEmpty() -> 5.5f
            else -> 0f
        }
        val titleW = p.width(pc.occ.title, 9f, WFont.P500)
        var tx = maxOf(x0 + 3f, (x0 + x1) / 2f - (lead + titleW) / 2f)   // 이름은 늘 가운데(넘치면 왼쪽부터)
        if (pc.occ.isLunar) {
            drawMoon(p, tx, y0 + (S.CHIP_H - MOON_SIZE) / 2f, MOON_SIZE, alpha(fg, a * 0.75f))
        } else if (pc.occ.time.isNotEmpty()) {
            p.circle(tx + 2f, y0 + S.CHIP_H / 2f, 2f, fgA)
        }
        tx += lead
        p.text(pc.occ.title, tx, y0 + 9.6f, 9f, WFont.P500, fgA, clipR = x1 - 1f)
    }
    for (m in more) {
        val y0 = gt + rh * m.row + S.LANE_TOP + S.LANE * m.lane
        p.text("+${m.count}", gl + cw * m.col + cw / 2f, y0 + 9.2f, 8.5f, WFont.P600, alpha(S.SOFT, if (m.inMonth) 1f else 0.45f), align = 1)
    }
}

// ---------- 음력 표시: 달 그림(선) — 앱 아이콘 Ico.Moon 과 같은 모양 ----------

private const val MOON_SIZE = 8f

/** 24 칸 기준 달 윤곽(바깥 큰 호 + 안쪽 작은 호). SVG "M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z" 와 같음. */
private val MOON_PTS: List<Pair<Float, Float>> = run {
    val r = 7.5
    val (x1, y1) = 19.0 to 14.5
    val (x2, y2) = 9.5 to 5.0
    val mx = (x1 + x2) / 2; val my = (y1 + y2) / 2
    val d = Math.hypot(x2 - x1, y2 - y1)
    val h = Math.sqrt(r * r - d * d / 4)
    val ux = (x2 - x1) / d; val uy = (y2 - y1) / d
    val co = (mx + uy * h) to (my - ux * h)   // 바깥 호 중심(아이콘 가운데 쪽)
    val ci = (mx - uy * h) to (my + ux * h)   // 안쪽 호 중심(오른쪽 위)
    fun ang(c: Pair<Double, Double>, x: Double, y: Double) = Math.atan2(y - c.second, x - c.first)
    val pts = ArrayList<Pair<Float, Float>>()
    // 안쪽 작은 호: (19,14.5) → (9.5,5), 각도 증가
    val i0 = ang(ci, x1, y1); var i1 = ang(ci, x2, y2); if (i1 < i0) i1 += 2 * Math.PI
    for (k in 0..10) { val t = i0 + (i1 - i0) * k / 10; pts += (ci.first + r * Math.cos(t)).toFloat() to (ci.second + r * Math.sin(t)).toFloat() }
    // 바깥 큰 호: (9.5,5) → (19,14.5), 긴 쪽으로(각도 감소)
    val o0 = ang(co, x2, y2); var o1 = ang(co, x1, y1); if (o1 > o0) o1 -= 2 * Math.PI
    for (k in 1..20) { val t = o0 + (o1 - o0) * k / 20; pts += (co.first + r * Math.cos(t)).toFloat() to (co.second + r * Math.sin(t)).toFloat() }
    pts
}

/** (x, y) = 왼쪽 위, size = 한 변. */
private fun drawMoon(p: Painter, x: Float, y: Float, size: Float, color: Int) {
    val k = size / 24f
    for (i in 1 until MOON_PTS.size) {
        val (ax, ay) = MOON_PTS[i - 1]; val (bx, by) = MOON_PTS[i]
        p.line(x + ax * k, y + ay * k, x + bx * k, y + by * k, color, width = 2f * k)   // 앱 아이콘과 같은 굵기(24 칸에 2)
    }
}
