package com.gyeotduri.desk.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.TextUnit
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.snapping.rememberSnapFlingBehavior
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.gyeotduri.desk.core.BEFORES
import com.gyeotduri.desk.core.MAX_SPAN_DAYS
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.beforeText
import com.gyeotduri.desk.core.dow
import java.time.LocalDate
import java.time.YearMonth

// 일정 입력창의 시간(칸 안 돌림판) · 알림 · 기간 · 반복 창

/** 세 창(시간 · 기간 · 반복)의 내용 높이 — 모두 같게(시간 창 기준). */
private val POP_BODY = 300.dp

/** 따로 뜨는 창 틀: 제목 · 내용(높이 같음) · [왼쪽] … 취소 · 확인 */
@Composable
private fun PopFrame(
    title: String, onDismiss: () -> Unit, onOk: () -> Unit,
    left: (@Composable () -> Unit)? = null, bodyH: Dp = POP_BODY, body: @Composable ColumnScope.() -> Unit,
) {
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(
            Modifier.padding(horizontal = 28.dp).fillMaxWidth()
                .softShadow(RoundedCornerShape(22.dp), 14.dp).clip(RoundedCornerShape(22.dp)).background(Color.White)
                .padding(start = 18.dp, end = 18.dp, top = 18.dp, bottom = 14.dp),
        ) {
            Text(title, style = ts(17.sp, W7), modifier = Modifier.padding(start = 2.dp, bottom = 10.dp))
            Column(Modifier.fillMaxWidth().height(bodyH), content = body)
            Row(Modifier.fillMaxWidth().padding(top = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                left?.invoke()
                Spacer(Modifier.weight(1f))
                Pill("취소", height = 40.dp, onClick = onDismiss)
                Spacer(Modifier.width(8.dp))
                Pill("확인", primary = true, height = 40.dp, onClick = onOk)
            }
        }
    }
}

// ---------- 시간(칸 안에서 아래로 펼치는 돌림판) ----------

private val ROW3 = 36.dp
private const val LOOP = 400   // 시 · 분은 끝없이 도는 것처럼(같은 목록을 여러 번 이어 붙임)

/** 맨 위에 보이는 줄 번호(반 넘게 밀렸으면 다음 줄). 세 줄이 보이므로 가운데 = 이 값 + 1. */
private fun topIndex(s: LazyListState, rowPx: Float): Int =
    s.firstVisibleItemIndex + if (s.firstVisibleItemScrollOffset > rowPx / 2) 1 else 0

/**
 * 시간 돌림판: 왼쪽부터 오전/오후 · 시 · 분(1분 단위). 위아래 한 칸씩만 보임.
 * 위아래로 밀어 바꾸고, 가운데 숫자를 누르면 그 칸에 숫자를 직접 입력(시 → 분 차례).
 * time = "HH:mm"(24시간), 바뀔 때마다 onChange.
 */
@Composable
fun InlineTime(time: String, onChange: (String) -> Unit) {
    val h0 = time.takeIf { it.length == 5 }?.substring(0, 2)?.toIntOrNull()?.coerceIn(0, 23) ?: 9
    val m0 = time.takeIf { it.length == 5 }?.substring(3, 5)?.toIntOrNull()?.coerceIn(0, 59) ?: 0
    val rowPx = with(LocalDensity.current) { ROW3.toPx() }
    val apS = rememberLazyListState(h0 / 12)
    val hS = rememberLazyListState(12 * LOOP / 2 + h0 % 12 - 1)
    val mS = rememberLazyListState(60 * LOOP / 2 + m0 - 1)
    val scope = rememberCoroutineScope()
    val keyboard = LocalSoftwareKeyboardController.current
    val focus = LocalFocusManager.current
    val change by rememberUpdatedState(onChange)

    fun ap() = topIndex(apS, rowPx).coerceIn(0, 1)
    fun hr() = (topIndex(hS, rowPx) + 1) % 12
    fun mn() = (topIndex(mS, rowPx) + 1) % 60

    LaunchedEffect(Unit) {
        snapshotFlow { "%02d:%02d".format(ap() * 12 + hr(), mn()) }.collect { change(it) }
    }

    // 직접 입력: 0 없음 · 1 시 · 2 분
    var edit by remember { mutableStateOf(0) }
    var buf by remember { mutableStateOf("") }
    fun setHour(t: Int) {
        val h24 = when (t) { in 1..12 -> ap() * 12 + t % 12; in 13..23 -> t; 0, 24 -> 0; else -> return }
        scope.launch { apS.scrollToItem(h24 / 12); hS.scrollToItem(12 * LOOP / 2 + h24 % 12 - 1) }
    }
    fun setMin(t: Int) { if (t in 0..59) scope.launch { mS.scrollToItem(60 * LOOP / 2 + t - 1) } }
    fun finish() { edit = 0; buf = ""; keyboard?.hide(); focus.clearFocus() }
    fun commit() {
        val v = buf.toIntOrNull()
        when (edit) {
            1 -> { if (v != null) setHour(v); buf = ""; edit = 2 }
            2 -> { if (v != null) setMin(v); finish() }
        }
    }
    fun type(d: String) {
        buf = d
        val auto = d.length >= 2 || (d.length == 1 && d[0] > (if (edit == 1) '2' else '5'))
        if (auto) commit()
    }

    // 회색 상자 안 흰 가운데 줄 · 오전/오후 · 시 · 분이 1/3씩
    Box(Modifier.fillMaxWidth().height(ROW3 * 3).clip(RoundedCornerShape(14.dp)).background(G.Surface2), contentAlignment = Alignment.Center) {
        Box(Modifier.padding(horizontal = 6.dp).fillMaxWidth().height(ROW3).clip(RoundedCornerShape(10.dp)).background(Color.White))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Wheel3(apS, 2, false, rowPx, { if (it == 0) "오전" else "오후" }, 17.sp, null, Modifier.weight(1f))
            Wheel3(hS, 12, true, rowPx, { if (it == 0) "12" else "$it" }, 22.sp, { buf = ""; edit = 1 }, Modifier.weight(1f)) {
                if (edit == 1) NumField(buf, ::type, ImeAction.Next, ::commit) { if (edit == 1) finish() }
            }
            Wheel3(mS, 60, true, rowPx, { "%02d".format(it) }, 22.sp, { buf = ""; edit = 2 }, Modifier.weight(1f)) {
                if (edit == 2) NumField(buf, ::type, ImeAction.Done, ::commit) { if (edit == 2) finish() }
            }
        }
        // 시 · 분 사이 ':'(두 칸 경계 가운데)
        Row(Modifier.fillMaxWidth()) {
            Spacer(Modifier.weight(1f))
            Box(Modifier.weight(2f), contentAlignment = Alignment.Center) { Text(":", style = ts(20.sp, W7)) }
        }
    }
}

/** 세 줄짜리 돌림판 한 칸. cyclic = 끝없이 돎. 가운데를 누르면 onTapCenter, 다른 줄을 누르면 그 줄로. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Wheel3(
    state: LazyListState, count: Int, cyclic: Boolean, rowPx: Float, label: (Int) -> String, size: TextUnit,
    onTapCenter: (() -> Unit)?, modifier: Modifier = Modifier, overlay: @Composable () -> Unit = {},
) {
    val haptic = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val center by remember { derivedStateOf { topIndex(state, rowPx) + 1 } }
    LaunchedEffect(Unit) {
        var last = -1
        snapshotFlow { center }.collect { if (last >= 0 && it != last) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); last = it }
    }
    val total = if (cyclic) count * LOOP else count + 2
    Box(modifier.height(ROW3 * 3), contentAlignment = Alignment.Center) {
        LazyColumn(state = state, flingBehavior = rememberSnapFlingBehavior(state), modifier = Modifier.fillMaxSize()) {
            items(total) { i ->
                val v = if (cyclic) i % count else i - 1
                val blank = !cyclic && (i == 0 || i == count + 1)
                val mid = i == center
                Box(
                    Modifier.fillMaxWidth().height(ROW3).clickable(remember { MutableInteractionSource() }, indication = null, enabled = !blank) {
                        if (mid) onTapCenter?.invoke() else scope.launch { state.animateScrollToItem(i - 1) }
                    },
                    contentAlignment = Alignment.Center,
                ) {
                    if (!blank) Text(
                        label(v), textAlign = TextAlign.Center,
                        style = ts(if (mid) size else 16.sp, if (mid) W7 else W5, if (mid) G.Ink else G.Ink.copy(alpha = 0.4f), tnum = true),
                    )
                }
            }
        }
        overlay()
    }
}

/** 돌림판 가운데에 겹쳐 뜨는 숫자 입력칸(숫자 자판). */
@Composable
private fun NumField(value: String, onType: (String) -> Unit, ime: ImeAction, onIme: () -> Unit, onLeave: () -> Unit) {
    val req = remember { FocusRequester() }
    var had by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { delay(30); runCatching { req.requestFocus() } }
    BasicTextField(
        value = value,
        onValueChange = { onType(it.filter(Char::isDigit).take(2)) },
        singleLine = true,
        textStyle = ts(22.sp, W7, G.Accent, tnum = true).copy(textAlign = TextAlign.Center),
        cursorBrush = SolidColor(G.Accent),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword, imeAction = ime),
        keyboardActions = KeyboardActions(onNext = { onIme() }, onDone = { onIme() }),
        modifier = Modifier.size(58.dp, ROW3).focusRequester(req)
            .onFocusChanged { if (it.isFocused) had = true else if (had) onLeave() },
        decorationBox = { inner ->
            Box(
                Modifier.fillMaxSize().clip(RoundedCornerShape(9.dp)).background(Color.White).border(2.dp, G.Accent, RoundedCornerShape(9.dp)),
                contentAlignment = Alignment.Center,
            ) { inner() }
        },
    )
}

// ---------- 알림 ----------

/** 알림 창: 없음 · 정시 · 5분 전 · 10분 전 · 30분 전 · 1시간 전. 확인 → (알림, 몇 분 전) */
@Composable
fun AlarmPopup(alarm: Boolean, before: Int, onDone: (Boolean, Int) -> Unit, onDismiss: () -> Unit) {
    var sel by remember { mutableStateOf(if (alarm) before else -1) }
    PopFrame("알림", onDismiss, onOk = { onDone(sel >= 0, if (sel >= 0) sel else before) }) {
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(G.Surface2)) {
            (listOf(-1) + BEFORES).forEachIndexed { i, b ->
                if (i > 0) Box(Modifier.padding(start = 14.dp).fillMaxWidth().height(1.dp).background(G.LineSoft))
                val on = sel == b
                Row(
                    Modifier.fillMaxWidth().height(44.dp).clickable(remember { MutableInteractionSource() }, indication = null) { sel = b }.padding(horizontal = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(if (b < 0) "없음" else beforeText(b), style = ts(15.sp, if (on) W7 else W5, if (on) G.Accent else G.Ink), modifier = Modifier.weight(1f))
                    if (on) Icon(Ico.Check, null, tint = G.Accent, modifier = Modifier.size(17.dp))
                }
            }
        }
    }
}

// ---------- 기간(시작 ~ 끝 날짜) ----------

/**
 * 기간 창(큰 달력): 위에 '시작 ~ 끝' 두 칸(고르는 쪽이 보라 밑줄) · 며칠 동안 · 달력(시작~끝 이어서 칠함).
 * 시작을 고르면 바로 끝 고르기로 넘어감. 끝을 시작보다 앞에 누르면 그 날이 새 시작.
 * 확인 → (시작, 끝 또는 null=하루), 하루만 → 끝 지움.
 */
@Composable
fun RangePopup(start: LocalDate, end: LocalDate?, editEnd: Boolean, onDone: (LocalDate, LocalDate?) -> Unit, onDismiss: () -> Unit) {
    var s by remember { mutableStateOf(start) }
    var e by remember { mutableStateOf(end) }
    var active by remember { mutableStateOf(if (editEnd) 2 else 1) }
    var ym by remember { mutableStateOf(YearMonth.from(if (editEnd) end ?: start else start)) }
    val first = YearMonth.from(start).minusMonths(24)
    val last = YearMonth.from(start).plusMonths(24)
    fun pick(d: LocalDate) {
        if (active == 1) {
            s = d
            if (e != null && (e!! <= d || e!! > d.plusDays(MAX_SPAN_DAYS - 1L))) e = null
            active = 2
        } else when {
            d <= s -> { s = d; e = null }
            d > s.plusDays(MAX_SPAN_DAYS - 1L) -> {}
            else -> e = d
        }
    }
    PopFrame(
        "기간", onDismiss, onOk = { onDone(s, e) }, bodyH = 392.dp,
        left = if (e != null) { { Text("하루만", style = ts(15.sp, W6, G.Red), modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable { e = null; active = 2 }.padding(horizontal = 4.dp, vertical = 8.dp)) } } else null,
    ) {
        // 시작 ~ 끝
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom) {
            RangeHead("시작", "${s.monthValue}월 ${s.dayOfMonth}일 (${DAYS_KO[s.dow]})", active == 1, Modifier.weight(1f)) { active = 1; ym = YearMonth.from(s) }
            Text("~", style = ts(18.sp, W6, G.InkFaint), modifier = Modifier.padding(horizontal = 8.dp, vertical = 8.dp))
            RangeHead("끝", e?.let { "${it.monthValue}월 ${it.dayOfMonth}일 (${DAYS_KO[it.dow]})" } ?: "하루", active == 2, Modifier.weight(1f)) { active = 2; ym = YearMonth.from(e ?: s) }
        }
        Text(
            e?.let { "${java.time.temporal.ChronoUnit.DAYS.between(s, it) + 1}일 동안" } ?: if (active == 2) "끝나는 날을 누르면 여러 날이 돼요" else "시작하는 날을 눌러 주세요",
            style = ts(13.sp, W6, if (e != null) G.Accent else G.InkSoft), modifier = Modifier.padding(start = 2.dp, top = 8.dp, bottom = 6.dp),
        )
        Row(Modifier.fillMaxWidth().height(34.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("${ym.year}년 ${ym.monthValue}월", style = ts(15.sp, W7, tnum = true), modifier = Modifier.weight(1f).padding(start = 4.dp))
            Box(Modifier.size(32.dp).alpha(if (ym > first) 1f else 0.25f).clip(RoundedCornerShape(8.dp)).clickable(enabled = ym > first) { ym = ym.minusMonths(1) }, contentAlignment = Alignment.Center) {
                Icon(Ico.Prev, "이전 달", tint = G.Ink, modifier = Modifier.size(18.dp))
            }
            Box(Modifier.size(32.dp).alpha(if (ym < last) 1f else 0.25f).clip(RoundedCornerShape(8.dp)).clickable(enabled = ym < last) { ym = ym.plusMonths(1) }, contentAlignment = Alignment.Center) {
                Icon(Ico.Next, "다음 달", tint = G.Ink, modifier = Modifier.size(18.dp))
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 2.dp, bottom = 2.dp)) {
            for (i in 0 until 7) Text(DAYS_KO[i], style = ts(12.sp, W6, when (i) { 0 -> G.Sun; 6 -> G.Sat; else -> G.InkFaint }), textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
        }
        val lead = ym.atDay(1).dow
        val cells = List(lead) { null } + (1..ym.lengthOfMonth()).map { ym.atDay(it) }
        cells.chunked(7).forEach { week ->
            Row(Modifier.fillMaxWidth().height(40.dp)) {
                for (c in 0 until 7) {
                    val d = week.getOrNull(c)
                    Box(Modifier.weight(1f).fillMaxHeight(), contentAlignment = Alignment.Center) {
                        if (d != null) RangeDay(d, c, s, e) { pick(d) }
                    }
                }
            }
        }
    }
}

@Composable
private fun RangeHead(label: String, value: String, on: Boolean, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.clip(RoundedCornerShape(10.dp)).clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick).padding(horizontal = 4.dp, vertical = 4.dp)) {
        Text(label, style = ts(12.5.sp, W6, if (on) G.Accent else G.InkSoft))
        Text(value, maxLines = 1, style = ts(17.sp, W7, if (on) G.Accent else G.Ink, tnum = true), modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
        Box(Modifier.fillMaxWidth().height(2.dp).clip(RoundedCornerShape(1.dp)).background(if (on) G.Accent else G.LineSoft))
    }
}

@Composable
private fun RangeDay(d: LocalDate, col: Int, s: LocalDate, e: LocalDate?, onPick: () -> Unit) {
    val inRange = e != null && d >= s && d <= e
    val edge = d == s || d == e
    Box(Modifier.fillMaxWidth().fillMaxHeight().clickable(remember { MutableInteractionSource() }, indication = null, onClick = onPick), contentAlignment = Alignment.Center) {
        if (inRange) {
            val l = d == s || col == 0
            val r = d == e || col == 6
            Box(
                Modifier.fillMaxWidth().height(34.dp).padding(start = if (d == s) 3.dp else 0.dp, end = if (d == e) 3.dp else 0.dp)
                    .clip(RoundedCornerShape(topStart = if (l) 17.dp else 0.dp, bottomStart = if (l) 17.dp else 0.dp, topEnd = if (r) 17.dp else 0.dp, bottomEnd = if (r) 17.dp else 0.dp))
                    .background(G.AccentSoft),
            )
        }
        if (edge) Box(Modifier.size(34.dp).clip(CircleShape).background(G.Accent))
        Text(
            "${d.dayOfMonth}", style = ts(15.sp, if (edge) W7 else W6, tnum = true, color = when {
                edge -> Color.White
                inRange -> G.Accent
                col == 0 -> G.Sun
                col == 6 -> G.Sat
                else -> G.Ink
            }),
        )
    }
}

// ---------- 반복(입력 양식 안에서 아래로 펼침) ----------

/** 안 함 · 매주 · 매월 · 매년 버튼 + 매주면 일~토 동그라미. 바뀔 때마다 onChange(규칙, 요일). */
@Composable
fun RepeatInline(base: LocalDate, repeat: String, days: Set<Int>, start: Dp = 41.dp, end: Dp = 2.dp, onChange: (String, Set<Int>) -> Unit) {
    val haptic = LocalHapticFeedback.current
    val ds = days.ifEmpty { setOf(base.dow) }
    Column(Modifier.fillMaxWidth().padding(start = start, end = end, bottom = 10.dp)) {
        Row(Modifier.fillMaxWidth().height(38.dp).clip(RoundedCornerShape(11.dp)).background(G.Surface2).padding(3.dp)) {
            listOf("" to "안 함", "weekly" to "매주", "monthly" to "매월", "yearly" to "매년").forEach { (v, t) ->
                val on = repeat == v
                Box(
                    Modifier.weight(1f).fillMaxHeight().clip(RoundedCornerShape(8.dp)).background(if (on) Color.White else Color.Transparent)
                        .clickable(remember { MutableInteractionSource() }, indication = null) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onChange(v, ds) },
                    contentAlignment = Alignment.Center,
                ) { Text(t, style = ts(14.sp, if (on) W7 else W5, if (on) G.Accent else G.InkSoft)) }
            }
        }
        if (repeat == "weekly") {
            Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                for (dd in 0..6) {
                    val sel = dd in ds
                    Box(
                        Modifier.size(34.dp).clip(CircleShape).background(if (sel) G.Accent else G.Surface2)
                            .clickable { val nd = if (sel) ds - dd else ds + dd; if (nd.isNotEmpty()) onChange("weekly", nd) },
                        contentAlignment = Alignment.Center,
                    ) { Text(DAYS_KO[dd], style = ts(13.sp, W6, when { sel -> Color.White; dd == 0 -> G.Sun; dd == 6 -> G.Sat; else -> G.InkSoft })) }
                }
            }
        }
    }
}

/** 목록에 보이는 반복 값: 매주 월·수 · 매월 · 매년 · 안 함 */
fun repeatLabel(repeat: String, days: Set<Int>): String = when (repeat) {
    "weekly" -> "매주 " + (0..6).filter { it in days }.joinToString("·") { DAYS_KO[it] }
    "monthly" -> "매월"
    "yearly" -> "매년"
    else -> "안 함"
}
