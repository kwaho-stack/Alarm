package com.gyeotduri.desk.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.snapping.rememberSnapFlingBehavior
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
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
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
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
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.gyeotduri.desk.core.BEFORES
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.beforeText
import com.gyeotduri.desk.core.dow
import java.time.LocalDate
import java.time.YearMonth

// 일정 입력창의 시간 · 기간 · 반복: 목록 한 줄씩(아이폰 설정처럼), 누르면 같은 크기의 창이 따로 뜸

/** 세 창(시간 · 기간 · 반복)의 내용 높이 — 모두 같게(시간 창 기준). */
private val POP_BODY = 300.dp
private val WHEEL_ROW = 30.dp

/** 목록 한 줄: 아이콘 · 이름 … 값 › */
class OptRow(val icon: ImageVector, val label: String, val value: String, val on: Boolean, val onClick: () -> Unit)

@Composable
fun OptionRows(rows: List<OptRow>) {
    val haptic = LocalHapticFeedback.current
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(G.Surface2)) {
        rows.forEachIndexed { i, r ->
            if (i > 0) Box(Modifier.padding(start = 42.dp).fillMaxWidth().height(1.dp).background(G.LineSoft))
            val src = remember { MutableInteractionSource() }
            val pressed by src.collectIsPressedAsState()
            Row(
                Modifier.fillMaxWidth().height(44.dp).background(if (pressed) G.FillStrong else Color.Transparent)
                    .clickable(src, indication = null) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); r.onClick() }
                    .padding(start = 14.dp, end = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(r.icon, null, tint = G.InkSoft, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(12.dp))
                Text(r.label, style = ts(15.sp, W6), modifier = Modifier.weight(1f))
                Text(r.value, style = ts(15.sp, W6, if (r.on) G.Accent else G.InkFaint, tnum = true), maxLines = 1)
                Icon(Ico.Chevron, null, tint = G.InkFaint, modifier = Modifier.padding(start = 4.dp).size(15.dp))
            }
        }
    }
}

/** 따로 뜨는 창 틀: 제목 · 내용(높이 같음) · [왼쪽] … 취소 · 확인 */
@Composable
private fun PopFrame(
    title: String, onDismiss: () -> Unit, onOk: () -> Unit,
    left: (@Composable () -> Unit)? = null, body: @Composable ColumnScope.() -> Unit,
) {
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(
            Modifier.padding(horizontal = 28.dp).fillMaxWidth()
                .softShadow(RoundedCornerShape(22.dp), 14.dp).clip(RoundedCornerShape(22.dp)).background(Color.White)
                .padding(start = 18.dp, end = 18.dp, top = 18.dp, bottom = 14.dp),
        ) {
            Text(title, style = ts(17.sp, W7), modifier = Modifier.padding(start = 2.dp, bottom = 10.dp))
            Column(Modifier.fillMaxWidth().height(POP_BODY), content = body)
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

// ---------- 시간(알림 함께) ----------

/** 시간 창: 하루 종일 스위치 · 시:분 돌림판 · 알림 받기 + 몇 분 전. 확인 → (시간 "" = 하루 종일, 알림, 몇 분 전) */
@Composable
fun TimePopup(time: String, alarm: Boolean, before: Int, onDone: (String, Boolean, Int) -> Unit, onDismiss: () -> Unit) {
    val init = time.takeIf { it.length == 5 }
    var allDay by remember { mutableStateOf(init == null) }
    val h0 = init?.substring(0, 2)?.toIntOrNull() ?: 9
    val m0 = init?.substring(3, 5)?.toIntOrNull() ?: 0
    val hours = remember { (0..23).toList() }
    val mins = remember { ((0..55 step 5).toList() + m0).distinct().sorted() }   // 5분 단위(원래 값은 그대로 보임)
    val hState = rememberLazyListState(hours.indexOf(h0))
    val mState = rememberLazyListState(mins.indexOf(m0))
    var al by remember { mutableStateOf(alarm && init != null) }
    var bf by remember { mutableStateOf(before) }
    val rowPx = with(LocalDensity.current) { WHEEL_ROW.toPx() }
    PopFrame("시간", onDismiss, onOk = {
        if (allDay) onDone("", false, bf)
        else onDone("%02d:%02d".format(hours[wheelIndex(hState, rowPx, hours.size)], mins[wheelIndex(mState, rowPx, mins.size)]), al, bf)
    }) {
        Column(Modifier.fillMaxWidth().weight(1f).clip(RoundedCornerShape(12.dp)).background(G.Surface2).padding(vertical = 4.dp)) {
            Row(Modifier.fillMaxWidth().height(42.dp).padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("하루 종일", style = ts(15.sp, W6), modifier = Modifier.weight(1f))
                Switch(allDay, { allDay = it })
            }
            // 돌림판을 돌리면 하루 종일이 저절로 꺼짐
            Box(Modifier.fillMaxWidth().weight(1f).alpha(if (allDay) 0.35f else 1f), contentAlignment = Alignment.Center) {
                Box(Modifier.padding(horizontal = 10.dp).fillMaxWidth().height(WHEEL_ROW + 6.dp).clip(RoundedCornerShape(9.dp)).background(Color.White))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Wheel(hState, hours.map { "%02d".format(it) }, rowPx) { allDay = false }
                    Text(":", style = ts(20.sp, W7), modifier = Modifier.padding(horizontal = 18.dp))
                    Wheel(mState, mins.map { "%02d".format(it) }, rowPx) { allDay = false }
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Column(Modifier.fillMaxWidth().alpha(if (allDay) 0.4f else 1f).clip(RoundedCornerShape(12.dp)).background(G.Surface2).padding(bottom = 10.dp)) {
            Row(Modifier.fillMaxWidth().height(44.dp).padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Ico.Bell, null, tint = G.InkSoft, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(10.dp))
                Text("알림 받기", style = ts(15.sp, W6), modifier = Modifier.weight(1f))
                Switch(al && !allDay, { if (!allDay) al = it })
            }
            Row(Modifier.fillMaxWidth().padding(horizontal = 10.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                BEFORES.forEach { b ->
                    val on = b == bf && al && !allDay
                    Box(
                        Modifier.weight(1f).height(34.dp).then(if (on) Modifier.shadow(1.dp, RoundedCornerShape(9.dp)) else Modifier)
                            .clip(RoundedCornerShape(9.dp)).background(if (on) Color.White else Color.Transparent)
                            .clickable(enabled = !allDay) { bf = b; al = true },
                        contentAlignment = Alignment.Center,
                    ) { Text(beforeText(b), style = ts(12.sp, if (on) W7 else W6, if (on) G.Accent else G.InkSoft), maxLines = 1) }
                }
            }
        }
    }
}

/** 돌림판에서 가운데 줄의 번호(위아래 빈 줄 2개씩). */
private fun wheelIndex(s: LazyListState, rowPx: Float, n: Int): Int =
    (s.firstVisibleItemIndex + if (s.firstVisibleItemScrollOffset > rowPx / 2) 1 else 0).coerceIn(0, n - 1)

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Wheel(state: LazyListState, items: List<String>, rowPx: Float, onUserScroll: () -> Unit) {
    val haptic = LocalHapticFeedback.current
    val sel by remember(items) { derivedStateOf { wheelIndex(state, rowPx, items.size) } }
    LaunchedEffect(state.isScrollInProgress) { if (state.isScrollInProgress) onUserScroll() }
    LaunchedEffect(Unit) {
        var last = -1
        snapshotFlow { sel }.collect { if (last >= 0 && it != last) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); last = it }
    }
    LazyColumn(state = state, flingBehavior = rememberSnapFlingBehavior(state), modifier = Modifier.width(64.dp).height(WHEEL_ROW * 5)) {
        items(2) { Spacer(Modifier.height(WHEEL_ROW)) }
        itemsIndexed(items) { i, t ->
            val d = kotlin.math.abs(i - sel)
            Text(
                t, textAlign = TextAlign.Center,
                style = ts(if (d == 0) 21.sp else 18.sp, if (d == 0) W7 else W5, G.Ink.copy(alpha = when (d) { 0 -> 1f; 1 -> 0.45f; else -> 0.18f }), tnum = true),
                modifier = Modifier.fillMaxWidth().height(WHEEL_ROW).wrapContentHeight(),
            )
        }
        items(2) { Spacer(Modifier.height(WHEEL_ROW)) }
    }
}

// ---------- 기간 ----------

/** 기간 창: 작은 달력에서 끝나는 날(시작일 다음 날 ~ 1년). 확인 → 끝나는 날, 지우기 → null */
@Composable
fun PeriodPopup(base: LocalDate, end: LocalDate?, onDone: (LocalDate?) -> Unit, onDismiss: () -> Unit) {
    var pick by remember { mutableStateOf(end) }
    var ym by remember { mutableStateOf(YearMonth.from(end ?: base)) }
    val first = YearMonth.from(base)
    val last = YearMonth.from(base.plusDays(365))
    PopFrame(
        "기간", onDismiss, onOk = { onDone(pick) },
        left = if (end != null) { { Text("지우기", style = ts(15.sp, W6, G.Red), modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable { onDone(null) }.padding(horizontal = 4.dp, vertical = 8.dp)) } } else null,
    ) {
        Row(Modifier.fillMaxWidth().height(34.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(pick?.let { "${it.monthValue}월 ${it.dayOfMonth}일까지" } ?: "끝나는 날을 눌러 주세요",
                style = ts(14.sp, W7, if (pick != null) G.Accent else G.InkSoft), modifier = Modifier.weight(1f).padding(start = 4.dp))
            Box(Modifier.size(30.dp).alpha(if (ym > first) 1f else 0.25f).clip(RoundedCornerShape(8.dp)).clickable(enabled = ym > first) { ym = ym.minusMonths(1) }, contentAlignment = Alignment.Center) {
                Icon(Ico.Prev, "이전 달", tint = G.Ink, modifier = Modifier.size(17.dp))
            }
            Text("${ym.year}년 ${ym.monthValue}월", style = ts(14.sp, W7, tnum = true), modifier = Modifier.padding(horizontal = 4.dp))
            Box(Modifier.size(30.dp).alpha(if (ym < last) 1f else 0.25f).clip(RoundedCornerShape(8.dp)).clickable(enabled = ym < last) { ym = ym.plusMonths(1) }, contentAlignment = Alignment.Center) {
                Icon(Ico.Next, "다음 달", tint = G.Ink, modifier = Modifier.size(17.dp))
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 2.dp)) {
            for (i in 0 until 7) Text(DAYS_KO[i], style = ts(12.sp, W6, when (i) { 0 -> G.Sun; 6 -> G.Sat; else -> G.InkFaint }), textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
        }
        val lead = ym.atDay(1).dow
        val cells = List(lead) { null } + (1..ym.lengthOfMonth()).map { ym.atDay(it) }
        cells.chunked(7).forEach { week ->
            Row(Modifier.fillMaxWidth().height(32.dp)) {
                for (c in 0 until 7) {
                    val d = week.getOrNull(c)
                    Box(Modifier.weight(1f).fillMaxHeight(), contentAlignment = Alignment.Center) {
                        if (d != null) DayDot(d, c, base, pick) { pick = d }
                    }
                }
            }
        }
        Spacer(Modifier.weight(1f))
        Text("기간을 정하면 반복은 쓸 수 없어요", style = ts(12.sp, W5, G.InkFaint), modifier = Modifier.padding(start = 4.dp))
    }
}

@Composable
private fun DayDot(d: LocalDate, col: Int, base: LocalDate, pick: LocalDate?, onPick: () -> Unit) {
    val ok = d > base && d <= base.plusDays(365)
    val inRange = pick != null && d >= base && d <= pick
    val edge = inRange && (d == base || d == pick)
    Box(Modifier.fillMaxWidth().fillMaxHeight().clickable(remember { MutableInteractionSource() }, indication = null, enabled = ok, onClick = onPick), contentAlignment = Alignment.Center) {
        if (inRange && pick != base) {
            val l = d == base || col == 0
            val r = d == pick || col == 6
            Box(
                Modifier.fillMaxWidth().height(28.dp).padding(start = if (d == base) 4.dp else 0.dp, end = if (d == pick) 4.dp else 0.dp)
                    .clip(RoundedCornerShape(topStart = if (l) 14.dp else 0.dp, bottomStart = if (l) 14.dp else 0.dp, topEnd = if (r) 14.dp else 0.dp, bottomEnd = if (r) 14.dp else 0.dp))
                    .background(G.AccentSoft),
            )
        }
        if (edge || d == base) Box(Modifier.size(28.dp).clip(CircleShape).background(if (edge) G.Accent else G.AccentSoft))
        Text(
            "${d.dayOfMonth}", style = ts(14.sp, if (edge || d == base) W7 else W6, tnum = true, color = when {
                edge -> Color.White
                d == base -> G.Accent
                !ok -> G.InkFaint
                inRange -> G.Accent
                col == 0 -> G.Sun
                col == 6 -> G.Sat
                else -> G.Ink
            }),
        )
    }
}

// ---------- 반복 ----------

/** 반복 창: 안 함 · 매주(요일) · 매월 · 매년. 확인 → (규칙, 요일) */
@Composable
fun RepeatPopup(base: LocalDate, repeat: String, days: Set<Int>, hasEnd: Boolean, onDone: (String, Set<Int>) -> Unit, onDismiss: () -> Unit) {
    var rp by remember { mutableStateOf(if (hasEnd) "" else repeat) }
    var ds by remember { mutableStateOf(days.ifEmpty { setOf(base.dow) }) }
    PopFrame("반복", onDismiss, onOk = { onDone(rp, ds) }) {
        if (hasEnd) Text("기간 일정은 반복할 수 없어요 · 기간을 지우면 고를 수 있어요", style = ts(12.sp, W5, G.InkSoft), modifier = Modifier.padding(start = 4.dp, bottom = 8.dp))
        Column(Modifier.fillMaxWidth().alpha(if (hasEnd) 0.4f else 1f).clip(RoundedCornerShape(12.dp)).background(G.Surface2)) {
            listOf("" to "안 함", "weekly" to "매주", "monthly" to "매월", "yearly" to "매년").forEachIndexed { i, (v, t) ->
                if (i > 0) Box(Modifier.padding(start = 14.dp).fillMaxWidth().height(1.dp).background(G.LineSoft))
                val on = rp == v
                Row(
                    Modifier.fillMaxWidth().height(44.dp).clickable(remember { MutableInteractionSource() }, indication = null, enabled = !hasEnd) { rp = v }.padding(horizontal = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(t, style = ts(15.sp, if (on) W7 else W5, if (on) G.Accent else G.Ink), modifier = Modifier.weight(1f))
                    if (on) Icon(Ico.Check, null, tint = G.Accent, modifier = Modifier.size(17.dp))
                }
                if (v == "weekly" && on) {
                    Row(Modifier.fillMaxWidth().padding(start = 10.dp, end = 10.dp, bottom = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        for (dd in listOf(1, 2, 3, 4, 5, 6, 0)) {
                            val sel = dd in ds
                            Box(
                                Modifier.size(32.dp).clip(CircleShape).background(if (sel) G.Accent else Color.White)
                                    .clickable { val nd = if (sel) ds - dd else ds + dd; if (nd.isNotEmpty()) ds = nd },
                                contentAlignment = Alignment.Center,
                            ) { Text(DAYS_KO[dd], style = ts(13.sp, W6, when { sel -> Color.White; dd == 0 -> G.Sun; dd == 6 -> G.Sat; else -> G.InkSoft })) }
                        }
                    }
                }
            }
        }
    }
}

/** 목록에 보이는 반복 값: 매주 월·수 · 매월 · 매년 · 안 함 */
fun repeatLabel(repeat: String, days: Set<Int>): String = when (repeat) {
    "weekly" -> "매주 " + listOf(1, 2, 3, 4, 5, 6, 0).filter { it in days }.joinToString("·") { DAYS_KO[it] }
    "monthly" -> "매월"
    "yearly" -> "매년"
    else -> "안 함"
}
