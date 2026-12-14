package com.gyeotduri.desk.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.ui.graphics.graphicsLayer
import kotlin.math.abs as absF
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupProperties
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.DayCell
import com.gyeotduri.desk.core.Piece
import com.gyeotduri.desk.core.dow
import com.gyeotduri.desk.core.layoutMonth
import com.gyeotduri.desk.core.pieces
import com.gyeotduri.desk.core.visibleLanes
import com.gyeotduri.desk.data.Store
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.YearMonth
import java.time.temporal.ChronoUnit
import kotlin.math.roundToInt
import kotlin.math.abs

// 달 넘기기: 페이지 하나 = 한 달(가운데가 이번 달)
const val MONTH_PAGES = 2400
const val MONTH_PAGE0 = 1200
private val BASE_YM: YearMonth = YearMonth.now()
fun pageMonth(page: Int): YearMonth = BASE_YM.plusMonths((page - MONTH_PAGE0).toLong())
fun monthPage(ym: YearMonth): Int = MONTH_PAGE0 + (ym.year - BASE_YM.year) * 12 + (ym.monthValue - BASE_YM.monthValue)

// 칸 위 일정 줄: 줄 19 = 꼬리표 17 + 틈 2, 첫 줄은 칸 윗선에서 27
private val LANE = 19.dp
private val LANE_TOP = 27.dp
private val CHIP_H = 17.dp
private val GAP = 2.dp
/** 화면 좌우 여백 = 칸 사이 간격(격자를 화면 끝까지 꽉 채움). 머리·요일은 원래 자리(12dp) 그대로. */
private val SIDE = GAP
private val PAD = 1.dp   // 일정바와 칸 테두리 사이(양쪽)

/** 캘린더 — 데스크톱 캘린더 그대로(제목줄 · 요일 · 네모 칸 · 일정 막대). 좌우로 밀면 달이 넘어감. */
@Composable
fun CalendarScreen(pager: PagerState, request: OpenReq? = null, onOpened: () -> Unit = {}) {
    val scope = rememberCoroutineScope()
    val haptic = LocalHapticFeedback.current
    val ym = pageMonth(pager.currentPage)
    var sel by remember { mutableStateOf<LocalDate?>(null) }
    var editor by remember { mutableStateOf<EditorReq?>(null) }
    var lunarSheet by remember { mutableStateOf<String?>(null) }   // "" = 새로, id = 고치기
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    var pick by remember { mutableStateOf(false) }          // 달 고르기 창
    var pickClosedAt by remember { mutableStateOf(0L) }

    fun goMonth(target: YearMonth) {
        val p = monthPage(target).coerceIn(0, MONTH_PAGES - 1)
        scope.launch { if (abs(p - pager.currentPage) > 2) pager.scrollToPage(p) else pager.animateScrollToPage(p) }
    }
    fun openDay(d: LocalDate, id: String? = null) {
        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        sel = d
        editor = EditorReq(d, id)
    }

    // 홈에서 일정을 눌러 넘어온 경우: 그 달로 가서 그 날 · 그 일정을 엶
    LaunchedEffect(request) {
        val r = request ?: return@LaunchedEffect
        kotlinx.coroutines.delay(250)   // 캘린더가 먼저 보인 뒤 아래에서 창이 올라오게
        pager.scrollToPage(monthPage(YearMonth.from(r.date)))
        when {
            r.monthOnly -> { sel = null; editor = null }
            r.lunar && r.id != null -> lunarSheet = r.id
            else -> { sel = r.date; editor = EditorReq(r.date, r.id, add = r.add) }
        }
        onOpened()
    }

    Column(Modifier.fillMaxSize().padding(top = top + 6.dp, start = SIDE, end = SIDE, bottom = tabBarSpace() + 8.dp)) {
        // 2026년 12월 ⌄ (누르면 달 고르기) · [+ 음력 일정] [오늘] — 달 넘기기는 칸을 좌우로 밀기
        Row(Modifier.fillMaxWidth().padding(start = 14.dp - SIDE, end = 12.dp - SIDE, top = 0.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f)) {
                Row(
                    Modifier.clip(RoundedCornerShape(9.dp)).clickable(remember { MutableInteractionSource() }, indication = null) {
                        // 바깥을 눌러 닫힌 바로 그 손길로 다시 열리지 않게
                        if (System.currentTimeMillis() - pickClosedAt > 250) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); pick = !pick }
                    }.padding(vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("${ym.year}년 ${ym.monthValue}월", style = ts(21.sp, W7, spacing = (-0.02).em, tnum = true), maxLines = 1)
                    Spacer(Modifier.width(4.dp))
                    Icon(if (pick) Ico.Up else Ico.Down, "달 고르기", tint = G.InkSoft, modifier = Modifier.padding(top = 2.dp).size(16.dp))
                }
                if (pick) {
                    val dy = with(LocalDensity.current) { 42.dp.roundToPx() }
                    Popup(
                        alignment = Alignment.TopStart, offset = IntOffset(0, dy),
                        onDismissRequest = { pick = false; pickClosedAt = System.currentTimeMillis() },
                        properties = PopupProperties(focusable = true),
                    ) {
                        MonthPick(ym) { t ->
                            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            pick = false; pickClosedAt = System.currentTimeMillis(); goMonth(t)
                        }
                    }
                }
            }
            // 음력 일정 추가: + 만
            Box(
                Modifier.press { lunarSheet = "" }.clip(RoundedCornerShape(9.dp)).background(G.Surface2).size(30.dp),
                contentAlignment = Alignment.Center,
            ) {
                Icon(Ico.Plus, "음력 일정 추가", tint = G.Ink, modifier = Modifier.size(15.dp))
            }
            Spacer(Modifier.width(8.dp))
            Pill("오늘") { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); goMonth(YearMonth.now()) }
        }
        // 요일
        Row(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
            for (i in 0 until 7) {
                Text(
                    listOf("일", "월", "화", "수", "목", "금", "토")[i],
                    style = ts(11.sp, W6, when (i) { 0 -> G.Sun; 6 -> G.Sat; else -> G.InkSoft }),
                    textAlign = TextAlign.Center, modifier = Modifier.weight(1f),
                )
                if (i < 6) Spacer(Modifier.width(GAP))
            }
        }
        HorizontalPager(
            state = pager, modifier = Modifier.weight(1f).fillMaxWidth(), pageSpacing = 24.dp,
            beyondViewportPageCount = 1, key = { it },
        ) { page ->
            MonthGrid(
                ym = pageMonth(page),
                onDay = { d, inMonth ->
                    if (!inMonth) goMonth(YearMonth.from(d))
                    else if (sel == d && editor != null) { editor = null; sel = null }
                    else openDay(d)
                },
                onPiece = { p, d ->
                    when {
                        !p.inMonth -> goMonth(YearMonth.from(d))
                        // 칸 안 일정 막대를 눌러도 그날 일정 목록(카드)이 뜸
                        else -> openDay(d)
                    }
                },
                // 일정 꾹 눌러 끌기 → 놓은 날로 옮기기
                onMove = { id, delta -> if (Store.moveEvent(id, delta)) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove) },
                // 날짜 칸 눌러 끌기 → 고른 기간으로 새 일정
                onRange = { lo, hi -> haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); sel = lo; editor = EditorReq(lo, null, end = hi) },
                // 칸 위에서 좌우로 휙 넘기기 → 지난달 · 다음 달
                onFlick = { dir -> scope.launch { pager.animateScrollToPage(pager.currentPage + dir) } },
            )
        }
    }

    editor?.let { req ->
        EventSheet(req, onClose = { editor = null; sel = null }, onOpenLunar = { editor = null; sel = null; lunarSheet = it })
    }
    lunarSheet?.let { id -> LunarSheet(id, onClose = { lunarSheet = null }) }
}

@Composable
private fun Arrow(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, onClick: () -> Unit) {
    Box(Modifier.size(34.dp, 30.dp).clip(RoundedCornerShape(9.dp)).press(onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = G.Ink, modifier = Modifier.size(19.dp))
    }
}

/** 달 고르기 창: 위 ‹ 2026년 › 로 해 넘기기, 아래 1~12월(지금 보는 달 = 보라 칸, 이번 달 = 보라 글씨). */
@Composable
private fun MonthPick(cur: YearMonth, onPick: (YearMonth) -> Unit) {
    var y by remember { mutableIntStateOf(cur.year) }
    val now = YearMonth.now()
    val shape = RoundedCornerShape(16.dp)
    Column(
        Modifier.padding(8.dp).width(250.dp).shadow(16.dp, shape, ambientColor = G.Shadow.copy(alpha = 0.3f), spotColor = G.Shadow.copy(alpha = 0.3f))
            .clip(shape).background(Color.White).padding(12.dp),
    ) {
        Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Arrow(Ico.Prev, "이전 해") { y-- }
            Text("${y}년", style = ts(15.sp, W7, tnum = true), textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
            Arrow(Ico.Next, "다음 해") { y++ }
        }
        for (r in 0 until 3) {
            Row(Modifier.fillMaxWidth().padding(top = if (r > 0) 4.dp else 0.dp)) {
                for (c in 1..4) {
                    val m = r * 4 + c
                    val on = y == cur.year && m == cur.monthValue
                    val isNow = y == now.year && m == now.monthValue
                    Box(
                        Modifier.weight(1f).padding(horizontal = 2.dp).height(36.dp).clip(RoundedCornerShape(10.dp))
                            .background(if (on) G.Accent else Color.Transparent)
                            .clickable { onPick(YearMonth.of(y, m)) },
                        contentAlignment = Alignment.Center,
                    ) {
                        Text("${m}월", style = ts(14.sp, W6, if (on) Color.White else if (isNow) G.Accent else G.Ink, tnum = true))
                    }
                }
            }
        }
    }
}

/** 한 달 격자 + 일정 층 — 데스크톱 renderCal 과 같은 배치. */
@Composable
private fun MonthGrid(
    ym: YearMonth, onDay: (LocalDate, Boolean) -> Unit, onPiece: (Piece, LocalDate) -> Unit,
    onMove: (String, Long) -> Unit, onRange: (LocalDate, LocalDate) -> Unit, onFlick: (Int) -> Unit,
) {
    val lay = remember(ym, Store.events, Store.lunar) { layoutMonth(ym, Store.cal, Store.holidays) }
    val today = LocalDate.now()
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val cw = (maxWidth - GAP * 6) / 7
        val ch = (maxHeight - GAP * (lay.rows - 1)) / lay.rows
        val avail = (ch - LANE_TOP).value
        val res = remember(lay, avail) {
            pieces(lay, lay.need.map { n -> IntArray(7) { c -> visibleLanes(n[c], avail, LANE.value) } })
        }
        val limits = remember(lay, avail) { lay.need.map { n -> IntArray(7) { c -> visibleLanes(n[c], avail, LANE.value) } } }
        // 일정 꾹 눌러 끌기 = 옮기기 / 날짜 칸 눌러 바로 끌기 = 기간 고르기(빠르게 좌우로 휙 = 달 넘기기)
        val haptic = LocalHapticFeedback.current
        val density = LocalDensity.current
        var drag by remember(ym) { mutableStateOf<GridDrag?>(null) }
        var pressedCell by remember(ym) { mutableIntStateOf(-1) }   // 누르자마자 살짝 작아지는 칸
        var lastPressed by remember(ym) { mutableIntStateOf(-1) }   // 손을 뗀 뒤 원래 크기로 돌아오는 동안의 칸
        val sink by animateFloatAsState(if (pressedCell >= 0) 1f else 0f, tween(if (pressedCell >= 0) 70 else 160), label = "cellSink")
        fun sinkOf(cell: Int) = if (cell == lastPressed) sink else 0f
        val gridMod = Modifier.fillMaxSize().pointerInput(lay, cw, ch, res) {
            val cwp = cw.toPx(); val chp = ch.toPx(); val gp = GAP.toPx()
            fun cellAt(o: Offset): Int {
                val c = (o.x / (cwp + gp)).toInt().coerceIn(0, 6)
                val r = (o.y / (chp + gp)).toInt().coerceIn(0, lay.rows - 1)
                return r * 7 + c
            }
            fun chipAt(o: Offset): Piece? {
                val slop = 4.dp.toPx()
                return res.first.lastOrNull { p ->
                    val (x, y, w) = chipGeom(p, cw, ch)
                    o.x >= x.toPx() && o.x <= (x + w).toPx() && o.y >= y.toPx() - slop && o.y <= (y + CHIP_H).toPx() + slop
                }
            }
            detectDragGesturesAfterLongPress(
                onDragStart = { o ->
                    val hit = chipAt(o)
                    val at = cellAt(o)
                    drag = if (hit != null && !hit.occ.isLunar) GridDrag(hit, at, at, o) else null
                    if (drag != null) haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                },
                onDrag = { ch0, _ ->
                    val d = drag ?: return@detectDragGesturesAfterLongPress
                    ch0.consume()
                    val at = cellAt(ch0.position)
                    if (at != d.over) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    drag = d.copy(over = at, pos = ch0.position)
                },
                onDragEnd = {
                    val d = drag
                    drag = null
                    if (d != null && d.over != d.from) {
                        val a = lay.days[d.from].date
                        val b = lay.days[d.over].date
                        if (d.piece != null) onMove(d.piece.occ.id, ChronoUnit.DAYS.between(a, b))
                        else onRange(minOf(a, b), maxOf(a, b))
                    }
                },
                onDragCancel = { drag = null },
            )
        }.pointerInput(lay, cw, ch, res) {
            val cwp = cw.toPx(); val chp = ch.toPx(); val gp = GAP.toPx()
            fun cellAt(o: Offset): Int {
                val c = (o.x / (cwp + gp)).toInt().coerceIn(0, 6)
                val r = (o.y / (chp + gp)).toInt().coerceIn(0, lay.rows - 1)
                return r * 7 + c
            }
            fun onChip(o: Offset): Boolean {
                val slop = 4.dp.toPx()
                return res.first.any { p ->
                    val (x, y, w) = chipGeom(p, cw, ch)
                    o.x >= x.toPx() && o.x <= (x + w).toPx() && o.y >= y.toPx() - slop && o.y <= (y + CHIP_H).toPx() + slop
                }
            }
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false)
                val o = down.position
                val from = cellAt(o)
                if (onChip(o) || !lay.days[from].inMonth) return@awaitEachGesture   // 일정 위는 누르기 · 꾹 눌러 옮기기 그대로
                pressedCell = from
                lastPressed = from
                var started = false
                var last = o
                try {
                    while (true) {
                        val ev = awaitPointerEvent()
                        val c = ev.changes.firstOrNull { it.id == down.id } ?: break
                        if (!c.pressed) {
                            if (started) {
                                val d = drag
                                drag = null
                                val dx = last.x - o.x; val dy = last.y - o.y
                                val quick = c.uptimeMillis - down.uptimeMillis < 260
                                if (quick && absF(dx) > 56.dp.toPx() && absF(dx) > absF(dy) * 1.5f) {
                                    onFlick(if (dx < 0) 1 else -1)          // 휙 넘김 = 달 넘기기
                                } else if (d != null && d.over != d.from) {
                                    val a = lay.days[d.from].date; val b = lay.days[d.over].date
                                    onRange(minOf(a, b), maxOf(a, b))
                                } else onDay(lay.days[from].date, true)      // 같은 칸 안에서만 움직임 = 누르기
                            }
                            break
                        }
                        last = c.position
                        if (!started && (c.position - o).getDistance() > viewConfiguration.touchSlop) {
                            // 누르자마자 옆으로 쭉 밀면 = 달 넘기기: 칸 끌기는 시작하지 않고 넘김 화면(페이저)에 맡김
                            val sx = c.position.x - o.x; val sy = c.position.y - o.y
                            if (c.uptimeMillis - down.uptimeMillis < SWIPE_MS && absF(sx) > absF(sy)) break
                            started = true
                            drag = GridDrag(null, from, from, c.position)
                        }
                        if (started) {
                            c.consume()   // 끌기 시작하면 달 넘기기(옆으로 밀기)보다 기간 고르기가 먼저
                            val d = drag ?: break
                            val at = cellAt(c.position)
                            if (at != d.over && lay.days[at].inMonth) {
                                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                drag = d.copy(over = at, pos = c.position)
                            }
                        }
                    }
                } finally {
                    pressedCell = -1
                    if (drag?.piece == null) drag = null
                }
            }
        }
        val dg = drag
        val lit: (Int) -> Boolean = { i ->
            when {
                dg == null || dg.over == dg.from -> false
                dg.piece != null -> i == dg.over
                else -> i in minOf(dg.from, dg.over)..maxOf(dg.from, dg.over)
            }
        }
        // 칸 · 일정 위를 감싸는 틀(자식이 먼저 누름을 받고, 꾹 눌러 끌기는 이 틀이 받음)
        Box(gridMod) {
            // 1) 날짜 칸
            lay.days.forEachIndexed { i, d ->
                DayBox(d, d.date == today, lit(i), pressedCell == i, sinkOf(i), Modifier.offset(x = (cw + GAP) * (i % 7), y = (ch + GAP) * (i / 7)).size(cw, ch)) {
                    onDay(d.date, d.inMonth)
                }
            }
            // 2) 휴일 이름(그 칸 첫 줄, 빨간 글씨)
            lay.days.forEachIndexed { i, d ->
                val r = i / 7
                val c = i % 7
                if (d.holName != null && limits[r][c] >= 1) {
                    Text(
                        d.holName, style = ts(9.5.sp, W6, G.Sun), maxLines = 1, softWrap = false, overflow = TextOverflow.Clip, textAlign = TextAlign.Center,
                        modifier = Modifier.offset(x = (cw + GAP) * c + 2.dp, y = (ch + GAP) * r + LANE_TOP + 1.dp).width(cw - 4.dp)
                            .shrinkWith(sinkOf(i), (ch + GAP) * r + ch / 2, (ch + GAP) * r + LANE_TOP + 7.dp, 0.dp),
                    )
                }
            }
            // 3) 일정·기간 막대
            res.first.forEach { p ->
                // 하루짜리 토막은 누른 칸과 함께 작아짐(여러 칸에 걸친 막대는 그대로)
                val sk = if (p.c0 == p.c1) sinkOf(p.row * 7 + p.c0) else 0f
                Chip(p, cw, ch, dimmed = dg?.piece?.occ?.id == p.occ.id, sink = sk) { onPiece(p, lay.days[p.row * 7 + p.c0].date) } }
            // 4) '+N'
            res.second.forEach { m ->
                Text(
                    "+${m.count}", style = ts(9.5.sp, W7, G.InkSoft), textAlign = TextAlign.Center,
                    modifier = Modifier.offset(x = (cw + GAP) * m.col, y = (ch + GAP) * m.row + LANE_TOP + LANE * m.lane).width(cw)
                        .shrinkWith(sinkOf(m.row * 7 + m.col), (ch + GAP) * m.row + ch / 2, (ch + GAP) * m.row + LANE_TOP + LANE * m.lane + 7.dp, 0.dp)
                        .alpha(if (m.inMonth) 1f else 0.45f),
                )
            }
            // 5) 옮기는 중: 손가락 위에 떠 있는 일정
            dg?.piece?.let { p ->
                val c = evColor(p.occ.color)
                Row(
                    Modifier.offset { IntOffset((dg.pos.x - with(density) { 24.dp.toPx() }).roundToInt(), (dg.pos.y - with(density) { 44.dp.toPx() }).roundToInt()) }
                        .softShadow(RoundedCornerShape(7.dp), 6.dp).clip(RoundedCornerShape(7.dp))
                        .then(if (c.brush != null) Modifier.background(c.brush) else Modifier.background(c.cb))
                        .height(26.dp).padding(horizontal = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (p.occ.time.isNotEmpty()) { Box(Modifier.size(6.dp).background(c.cf, CircleShape)); Spacer(Modifier.width(4.dp)) }
                    Text(p.occ.title, style = ts(13.sp, W7, c.cf), maxLines = 1)
                }
            }
        }
    }
}

/** 누르고 이 시간(ms) 안에 옆으로 밀기 시작하면 달 넘기기, 더 머물렀다 끌면 기간 고르기. */
private const val SWIPE_MS = 180L

/** 누른 칸이 작아지는 정도(94%). */
private const val SHRINK = 0.06f

/**
 * 칸 위에 따로 그린 것(일정 토막·휴일·+N)을 누른 칸의 가운데를 기준으로 함께 작게.
 * cy = 칸 가운데 y, ey = 이 요소 가운데 y, dx = 칸 가운데 x − 이 요소 가운데 x.
 */
private fun Modifier.shrinkWith(sink: Float, cy: Dp, ey: Dp, dx: Dp): Modifier =
    if (sink <= 0f) this else graphicsLayer {
        val k = 1f - SHRINK * sink
        scaleX = k; scaleY = k
        translationX = (1f - k) * dx.toPx()
        translationY = (1f - k) * (cy - ey).toPx()
    }

/** 꾹 눌러 끌기 상태: piece 가 있으면 일정 옮기기, 없으면 기간 고르기. from·over = 칸 번호, pos = 손가락 위치(px). */
private data class GridDrag(val piece: Piece?, val from: Int, val over: Int, val pos: Offset)

/** 일정 토막의 자리(x, y, 너비) — 그리기와 꾹 눌러 찾기에 같이 씀. */
private fun chipGeom(p: Piece, cw: Dp, ch: Dp): Triple<Dp, Dp, Dp> {
    val padL = when { p.joinL && p.inMonth -> -GAP; p.joinL || p.contL -> 0.dp; else -> PAD }
    val padR = when { p.joinR && p.inMonth -> -GAP; p.joinR || p.contR -> 0.dp; else -> PAD }
    val x = (cw + GAP) * p.c0 + padL
    val w = cw * (p.c1 - p.c0 + 1) + GAP * (p.c1 - p.c0) - padL - padR
    val y = (ch + GAP) * p.row + LANE_TOP + LANE * p.lane
    return Triple(x, y, w)
}

@Composable
private fun DayBox(d: DayCell, isToday: Boolean, lit: Boolean, held: Boolean, ext: Float, modifier: Modifier, onClick: () -> Unit) {
    val src = remember { MutableInteractionSource() }
    val pressed by src.collectIsPressedAsState()
    val down = held || pressed
    val shape = RoundedCornerShape(10.dp)
    val bg = when { down || lit -> Color(0xFFF0EDFF); d.inMonth -> G.Cell; else -> G.CellOut }   // lit = 끌어서 놓을 칸 · 고른 기간
    // 누르면 칸과 그 안의 날짜가 함께 살짝 작아짐(그림자 없이). ext = 틀에서 받은 누름(일정 토막도 같은 값으로 작아짐)
    val own by animateFloatAsState(if (pressed) 1f else 0f, tween(if (pressed) 70 else 160), label = "sink")
    val sink = maxOf(own, ext)
    Box(
        modifier
            .graphicsLayer { val k = 1f - SHRINK * sink; scaleX = k; scaleY = k }
            .clip(shape)
            .background(bg)   // 눌러도 테두리 없이(누르는 동안만 연보라)
            .clickable(src, indication = null, onClick = onClick),
    ) {
        val dow = d.date.dow
        val numColor = when {
            isToday -> Color.White
            dow == 0 || d.holName != null -> G.Sun
            dow == 6 -> G.Sat
            else -> G.Ink
        }
        Box(
            Modifier
                .align(Alignment.TopCenter)
                .padding(top = 3.dp)
                .size(20.dp)
                .then(if (isToday) Modifier.shadow(5.dp, CircleShape, spotColor = G.Accent, ambientColor = G.Accent).background(G.Accent, CircleShape) else Modifier)
                .alpha(if (d.inMonth || isToday) 1f else 0.35f),
            contentAlignment = Alignment.Center,
        ) {
            Text("${d.date.dayOfMonth}", style = ts(12.sp, if (isToday) W7 else W6, numColor, tnum = true))
        }
    }
}

/** 일정 꼬리표·기간 막대 한 토막(연한 바탕 + 진한 글씨, 이어지는 쪽은 각지게). */
@Composable
private fun Chip(p: Piece, cw: Dp, ch: Dp, dimmed: Boolean = false, sink: Float = 0f, onClick: () -> Unit) {
    val c0 = evColor(p.occ.color)
    // 여러 날 막대: 바탕은 더 연하게 · 글씨는 한 단계 진하게(하루짜리 칩 색은 그대로) · 이름은 모두 가운데
    val long = p.c1 > p.c0 || p.contL || p.contR
    val c = if (long) barColor(c0) else c0
    val (x, y, w) = chipGeom(p, cw, ch)
    val r = 5.dp
    val shape = RoundedCornerShape(
        topStart = if (p.contL) 0.dp else r, bottomStart = if (p.contL) 0.dp else r,
        topEnd = if (p.contR) 0.dp else r, bottomEnd = if (p.contR) 0.dp else r,
    )
    Row(
        Modifier
            .offset(x = x, y = y)
            .size(w, CHIP_H)
            .shrinkWith(sink, (ch + GAP) * p.row + ch / 2, y + CHIP_H / 2, (cw + GAP) * p.c0 + cw / 2 - (x + w / 2))
            .alpha(if (dimmed) 0.3f else if (p.inMonth) 1f else 0.45f)   // 옮기는 중이면 원래 자리는 흐리게
            .clip(shape)
            .then(if (c.brush != null) Modifier.background(c.brush) else Modifier.background(c.cb))
            .clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick)
            .padding(horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,   // 이름은 늘 가운데
    ) {
        // 같은 줄에 이번 달 부분이 보이면 바깥 달 부분은 막대만(제목·점 없이)
        if (!p.bare) {
            if (p.occ.isLunar) Icon(Ico.Moon, "음력", tint = c.cf.copy(alpha = 0.75f), modifier = Modifier.padding(end = 2.dp).size(8.5.dp))
            else if (p.occ.time.isNotEmpty()) {
                Box(Modifier.size(5.dp).background(c.cf, CircleShape))
                Spacer(Modifier.width(2.dp))
            }
            Text(p.occ.title, style = ts(9.5.sp, W6, c.cf), maxLines = 1, softWrap = false, overflow = TextOverflow.Clip)
        }
    }
}
