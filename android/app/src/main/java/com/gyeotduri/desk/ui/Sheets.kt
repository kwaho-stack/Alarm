@file:OptIn(ExperimentalMaterial3Api::class)

package com.gyeotduri.desk.ui

import com.gyeotduri.desk.EditActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.BackHandler
import android.app.Activity
import android.os.Build
import android.view.ViewGroup
import android.view.WindowManager
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.SideEffect
import androidx.core.view.WindowCompat
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.window.DialogWindowProvider
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.Dialog
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.offset
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.ui.unit.coerceAtLeast
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DatePickerDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.BEFORES
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.data.GImporter
import com.gyeotduri.desk.core.COLORS
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.Ev
import com.gyeotduri.desk.core.LunarEv
import com.gyeotduri.desk.core.MAX_SPAN_DAYS
import com.gyeotduri.desk.core.Occ
import com.gyeotduri.desk.core.TITLE_MAX
import com.gyeotduri.desk.core.MEMO_MAX
import com.gyeotduri.desk.core.beforeText
import com.gyeotduri.desk.core.dayOrder
import com.gyeotduri.desk.core.dow
import com.gyeotduri.desk.core.newId
import com.gyeotduri.desk.core.normalizeTime
import com.gyeotduri.desk.core.ruleText
import com.gyeotduri.desk.core.timeDraft
import com.gyeotduri.desk.data.Store
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset
import java.time.temporal.ChronoUnit

/** 일정 입력창 열기: 그날(date), 고칠 일정 id(없으면 새 일정), end = 칸을 끌어 고른 기간의 끝날. */
data class EditorReq(val date: LocalDate, val id: String?, val end: LocalDate? = null, val add: Boolean = false)

private fun LocalDate.utcMillis() = atStartOfDay().toInstant(ZoneOffset.UTC).toEpochMilli()
private fun utcDate(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneOffset.UTC).toLocalDate()

/** 아래에서 올라오는 창(흰 바탕 · 손잡이). 데스크톱 말풍선 입력창과 같은 내용.
 *  키보드가 올라와도 창은 제자리(맨 위 시계·배터리 줄 아래에서 멈춤) — 창 크기는 그대로 두고
 *  키보드에 가린 만큼 안쪽 아래 여백을 늘려, 내용만 위로 스크롤되게 함. */
@Composable
private fun Sheet(onDismiss: () -> Unit, bg: Color = Color.White, hPad: Dp = 20.dp, content: @Composable ColumnScope.(close: () -> Unit) -> Unit) {
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val close: () -> Unit = { scope.launch { state.hide() }.invokeOnCompletion { onDismiss() } }
    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()   // 맨 위 시계·배터리 줄
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val imeBottom = WindowInsets.ime.asPaddingValues().calculateBottomPadding()      // 키보드 높이(없으면 0)
    val color by animateColorAsState(bg, tween(200), label = "sheetbg")
    ModalBottomSheet(
        onDismissRequest = onDismiss, sheetState = state, containerColor = color, tonalElevation = 0.dp,
        shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp),
        dragHandle = { Box(Modifier.padding(top = 8.dp, bottom = 6.dp).size(36.dp, 5.dp).clip(CircleShape).background(G.Line)) },
        contentWindowInsets = { WindowInsets(0, 0, 0, 0) },   // 키보드·내비게이션 줄 여백은 아래에서 직접(창이 키보드만큼 커지지 않게)
    ) {
        BoxWithConstraints(Modifier.fillMaxWidth()) {
            // 창 안쪽 최대 높이(손잡이 아래부터): 시계·배터리 줄(+ 조금)은 비워 둠
            val viewH = (maxHeight - statusTop - 8.dp).coerceAtLeast(0.dp)
            CompositionLocalProvider(LocalSheetH provides (viewH - navBottom).coerceAtLeast(0.dp)) {
                Column(
                    Modifier.fillMaxWidth().heightIn(max = viewH).verticalScroll(rememberScrollState())
                        .padding(start = hPad, end = hPad, bottom = 16.dp + maxOf(imeBottom, navBottom)),
                ) {
                    content(close)
                }
            }
        }
    }
}

/** 아래 창 안쪽이 쓸 수 있는 최대 높이(손잡이 아래부터). 모르면 Dp.Infinity. */
private val LocalSheetH = compositionLocalOf { Dp.Infinity }

@Composable
private fun SheetHead(title: String, onClose: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, style = ts(15.sp, W7, G.Accent), modifier = Modifier.weight(1f))
        Box(Modifier.size(32.dp).clip(RoundedCornerShape(9.dp)).press(onClick = onClose), contentAlignment = Alignment.Center) {
            Icon(Ico.Close, "닫기", tint = G.InkSoft, modifier = Modifier.size(18.dp))
        }
    }
}

/** 글자 칸 위아래 여백을 없애고 글자를 칸 가운데에(줄 맞춤용). */
private val TIGHT = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.Both)

/** 날짜 창 머리: "12월 17일 (목)" + 옆 회색 상자 "일정 3개" + 오른쪽 보라 + 버튼(36, 그림자 살짝). */
@Composable
private fun DayHead(d: LocalDate, count: Int, end: LocalDate?, showAdd: Boolean, onAdd: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(start = 2.dp, top = 4.dp, bottom = 16.dp), verticalAlignment = Alignment.CenterVertically) {
        // 글자 칸을 글자 크기에 딱 맞게(위아래 여백 없이) → 줄 가운데 = '목' 글자 가운데
        Text(
            "${d.monthValue}월 ${d.dayOfMonth}일 (${DAYS_KO[d.dow]})", maxLines = 1,
            style = ts(18.sp, W7, spacing = (-0.02).em, tnum = true, lineHeight = 18.sp).copy(lineHeightStyle = TIGHT),
        )
        Spacer(Modifier.width(7.dp))
        val chip = if (end != null) {
            val tail = if (end.monthValue != d.monthValue) "${end.monthValue}월 ${end.dayOfMonth}일" else "${end.dayOfMonth}일"
            "~ ${tail}까지"
        } else if (count == 0) "일정 없음" else "일정 ${count}개"
        // 회색 상자(높이 18): 상자 가운데 = 날짜 글자 가운데.
        // 상자 안 글자는 글꼴 본래 높이(윗여백 0.95 · 아랫여백 0.24) 그대로 가운데 → 한글 획의 위아래 가운데와 맞음
        Box(
            Modifier.height(18.dp).clip(RoundedCornerShape(5.dp)).background(G.Surface2).padding(horizontal = 6.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(chip, maxLines = 1, softWrap = false, style = ts(11.sp, W7, G.InkSoft, tnum = true))
        }
        Spacer(Modifier.weight(1f))
        // 입력 중엔 + 를 작아지며 숨김(자리는 그대로)
        val a by animateFloatAsState(if (showAdd) 1f else 0f, tween(160), label = "add")
        Box(Modifier.size(36.dp).graphicsLayer { alpha = a; scaleX = 0.6f + 0.4f * a; scaleY = 0.6f + 0.4f * a }) {
            Box(
                Modifier.size(36.dp).press(enabled = showAdd, onClick = onAdd)
                    .shadow(3.dp, CircleShape, ambientColor = G.Accent.copy(alpha = 0.5f), spotColor = G.Accent.copy(alpha = 0.5f))
                    .clip(CircleShape).background(G.Accent),
                contentAlignment = Alignment.Center,   // + 를 원 정가운데
            ) { Icon(Ico.Plus, "새 일정", tint = Color.White, modifier = Modifier.size(18.dp)) }
        }
    }
}

/** 시작~끝: "오전 7:00~8:00" · 오전/오후가 바뀌면 "오전 11:00~오후 1:00" */
private fun ampmRange(t: String, et: String): String {
    if (et.isEmpty()) return ampm(t)
    val a = ampm(t)
    val b = ampm(et)
    return if (a.take(2) == b.take(2)) "$a~${b.drop(3)}" else "$a~$b"
}

/** "14:30" → "오후 2:30" */
private fun ampm(t: String): String {
    val h = t.substringBefore(':').toIntOrNull() ?: return t
    val m = t.substringAfter(':', "00")
    return if (h < 12) "오전 ${if (h == 0) 12 else h}:$m" else "오후 ${if (h == 12) 12 else h - 12}:$m"
}

/** 그날 일정 2열 카드: 캘린더 칸 위에서부터의 순서대로 왼→오, 다음 줄 왼→오. 홀수면 마지막 줄 왼쪽 칸만. */
@Composable
fun DayCards(list: List<Occ>, day: LocalDate, onOpen: (Occ) -> Unit) {
    if (list.isEmpty()) {
        Text("이 날은 일정이 없어요", style = ts(14.sp, W5, G.InkFaint), modifier = Modifier.padding(start = 4.dp, top = 4.dp, bottom = 12.dp))
        return
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        list.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                pair.forEach { o -> DayCard(o, day, Modifier.weight(1f).fillMaxHeight()) { onOpen(o) } }
                if (pair.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

/** 카드 한 장: 위 아이콘+시간, 가운데 제목(2줄), 아래 기간·반복·알림.
 *  바탕은 일정 색을 아주 연하게(흰색에 30%), 테두리 없음. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DayCard(o: Occ, day: LocalDate, modifier: Modifier, onClick: () -> Unit) {
    val c = evColor(o.color)
    val ev = o.ev
    val lun = o.lun
    val (icon, tag) = when {
        lun != null -> Ico.Moon to "음력 ${lun.lm}.${lun.ld}"
        o.time.isEmpty() -> Ico.Cal to "하루 종일"
        else -> Ico.Clock to ampmRange(o.time, o.ev?.etime ?: "")
    }
    val subs = buildList<Pair<ImageVector?, String>> {
        if (lun != null) {
            if (lun.yearly) add(null to "매년")
        } else if (ev != null) {
            if (o.start != o.end) {
                val from = if (o.start == day) "~" else "${o.start.monthValue}.${o.start.dayOfMonth}~"
                add(null to "$from${o.end.monthValue}.${o.end.dayOfMonth} · ${ChronoUnit.DAYS.between(o.start, day) + 1}일째")
            }
            when (ev.repeat) {
                "weekly" -> add(Ico.Repeat to if (ev.days.size > 1) repeatLabel("weekly", ev.days.toSet()) else "매주")
                "monthly" -> add(Ico.Repeat to "매월")
                "yearly" -> add(Ico.Repeat to "매년")
            }
            if (ev.alarm && ev.time.isNotEmpty()) add(Ico.Bell to beforeText(ev.before))
        }
    }
    val shape = RoundedCornerShape(16.dp)
    Column(
        modifier.heightIn(min = 104.dp).press(onClick = onClick).clip(shape)
            .then(
                if (c.brush != null) Modifier.background(Color.White).background(c.brush, alpha = 0.3f)
                else Modifier.background(lerp(Color.White, c.cb, 0.3f)),
            )
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = c.cf, modifier = Modifier.size(13.dp))
            Spacer(Modifier.width(5.dp))
            Text(tag, style = ts(12.sp, W7, c.cf, tnum = true), maxLines = 1)
        }
        Spacer(Modifier.height(6.dp))
        Text(o.title, style = ts(15.5.sp, W7, Color(0xFF1D1D22), spacing = (-0.02).em, lineHeight = 20.sp), maxLines = 2, overflow = TextOverflow.Ellipsis)
        Spacer(Modifier.weight(1f))
        if (subs.isNotEmpty()) {
            Spacer(Modifier.height(6.dp))
            FlowRow(Modifier.alpha(0.75f), verticalArrangement = Arrangement.Center) {
                subs.forEachIndexed { i, (ic, t) ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (i > 0) Text(" · ", style = ts(12.sp, W6, c.cf))
                        if (ic != null) Icon(ic, null, tint = c.cf, modifier = Modifier.padding(end = 3.dp).size(12.dp))
                        Text(t, style = ts(12.sp, W6, c.cf, tnum = true), maxLines = 1)
                    }
                }
            }
        }
    }
}

/** 일정 제목(한 줄, 40자). */
@Composable
private fun TitleField(value: String, onChange: (String) -> Unit, placeholder: String, error: Boolean, focus: FocusRequester, onDone: () -> Unit) {
    var focused by remember { mutableStateOf(false) }
    val border by animateColorAsState(if (error) G.Red else if (focused) G.Accent else G.Line, tween(150), label = "tb")
    BasicTextField(
        value = value,
        onValueChange = { onChange(it.replace("\n", " ").take(TITLE_MAX)) },
        textStyle = ts(16.sp, W6),
        cursorBrush = SolidColor(G.Accent),
        singleLine = true,
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = Modifier.fillMaxWidth().focusRequester(focus).onFocusChanged { focused = it.isFocused },
        decorationBox = { inner ->
            Box(
                Modifier.fillMaxWidth().height(46.dp).clip(RoundedCornerShape(12.dp)).background(Color.White)
                    .border(1.5.dp, border, RoundedCornerShape(12.dp)).padding(horizontal = 12.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                if (value.isEmpty()) Text(placeholder, style = ts(16.sp, W5, G.InkFaint))
                inner()
            }
        },
    )
}

/** 색 고르기(데스크톱과 같은 8색). */
@Composable
private fun ColorRow(sel: String, dot: Dp = 32.dp, pad: PaddingValues = PaddingValues(horizontal = 2.dp, vertical = 14.dp), onPick: (String) -> Unit) {
    val haptic = LocalHapticFeedback.current
    Row(Modifier.fillMaxWidth().padding(pad), horizontalArrangement = Arrangement.SpaceBetween) {
        for (name in COLORS) {
            val c = evColor(name)
            val on = name == sel
            Box(
                Modifier.size(dot)
                    .then(if (on) Modifier.border(1.5.dp, c.cf, CircleShape) else Modifier)
                    .padding(if (on) 3.5.dp else 2.dp)
                    .clip(CircleShape)
                    .then(if (name == "prism") Modifier.background(PRISM_DOT) else Modifier.background(c.cb).border(1.5.dp, c.cf, CircleShape))
                    .clickable(remember { MutableInteractionSource() }, indication = null) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onPick(name) },
                contentAlignment = Alignment.Center,
            ) {
                if (on) Icon(Ico.Check, COLOR_NAMES[name], tint = if (name == "prism") Color.White else c.cf, modifier = Modifier.size(dot / 2))
            }
        }
    }
}

/** 회색 틀 5:5 — 왼쪽 글씨, 오른쪽 흰 칸(데스크톱 tseg). */
@Composable
private fun Seg(label: String, filled: Boolean, right: @Composable RowScope.() -> Unit) {
    Row(Modifier.fillMaxWidth().height(42.dp).clip(RoundedCornerShape(11.dp)).background(G.Surface2).padding(3.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = ts(14.sp, W6, if (filled) G.Ink else G.InkSoft), textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
        Row(Modifier.weight(1f).height(36.dp), verticalAlignment = Alignment.CenterVertically, content = right)
    }
}

/** 흰 칸(데스크톱 tseg__in 모양). */
private fun Modifier.whiteBox(error: Boolean = false) =
    this.shadow(1.dp, RoundedCornerShape(8.dp)).clip(RoundedCornerShape(8.dp)).background(Color.White)
        .then(if (error) Modifier.border(1.5.dp, G.Red, RoundedCornerShape(8.dp)) else Modifier)

/**
 * 편집 전체창: 화면 전체를 덮음(손잡이 없음 · 끌어내려도 안 닫힘). 열 때 아래에서 위로, 닫을 때 아래로.
 * leaving 이 true 가 되면 내려가는 움직임을 마친 뒤 onGone. 뒤로 가기 = onBack.
 */
// ---------- 입력 양식(A안: 회색 바탕 + 흰 카드 묶음) ----------

private val FormBg = Color(0xFFF2F2F6)

/** 흰 카드 하나(묶음). */
@Composable
private fun FCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) =
    Column(modifier.fillMaxWidth().padding(bottom = 10.dp).clip(RoundedCornerShape(16.dp)).background(Color.White), content = content)

/** 카드 안 줄 사이 선(왼쪽 들여서). */
@Composable
private fun FLine() = Box(Modifier.padding(start = 16.dp).fillMaxWidth().height(1.dp).background(G.LineSoft))

/** 카드 안 한 줄: 이름 … 값 · 오른쪽 내용 · ›(펼치면 ⌄). */
@Composable
private fun FRow(
    label: String, value: String? = null, valueColor: Color = G.InkSoft, chevron: Boolean = false, open: Boolean = false,
    enabled: Boolean = true, tint: Color = G.Ink, center: Boolean = false, onClick: (() -> Unit)? = null,
    trailing: (@Composable RowScope.() -> Unit)? = null,
) {
    val haptic = LocalHapticFeedback.current
    val turn by animateFloatAsState(if (open) 90f else 0f, tween(180), label = "fr")
    Row(
        Modifier.fillMaxWidth().heightIn(min = 46.dp).alpha(if (enabled) 1f else 0.45f)
            .then(if (onClick != null) Modifier.clickable(remember { MutableInteractionSource() }, indication = null, enabled = enabled) {
                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onClick()
            } else Modifier)
            .padding(start = 16.dp, end = 14.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = if (center) Arrangement.Center else Arrangement.Start,
    ) {
        Text(label, style = ts(15.sp, W6, tint), modifier = if (center) Modifier else Modifier.weight(1f))
        if (value != null) Text(value, style = ts(14.sp, W5, valueColor, tnum = true), maxLines = 1)
        trailing?.invoke(this)
        if (chevron) Icon(Ico.Chevron, null, tint = G.InkFaint, modifier = Modifier.padding(start = 4.dp).size(14.dp).rotate(turn))
    }
}

/** 시간 칩(누르면 돌림판). 고른 칩은 연보라, 하루 종일이면 흐리게. 너비는 가장 긴 "오후 12:00"에 맞춰 늘 같음. */
@Composable
private fun TimeChip(time: String, on: Boolean, bad: Boolean, dim: Boolean = false, width: Dp = Dp.Unspecified, onClick: () -> Unit) {
    val bg by animateColorAsState(if (on) G.AccentSoft else G.Surface2, tween(150), label = "tc")
    val a by animateFloatAsState(if (dim) 0.4f else 1f, tween(150), label = "tca")
    Box(
        Modifier.padding(start = 8.dp)
            .then(if (width != Dp.Unspecified) Modifier.offset(x = 2.dp).width(width) else Modifier)   // 돌림판 분 칸과 같은 너비 · 같은 오른쪽 끝
            .height(30.dp).alpha(a).clip(RoundedCornerShape(8.dp)).background(bg)
            .clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick).padding(horizontal = 6.dp),
        contentAlignment = Alignment.Center,
    ) {
        if (width == Dp.Unspecified) Text("오후 00:00", maxLines = 1, style = ts(14.sp, W7, Color.Transparent, tnum = true))   // 너비 맞춤용(안 보임)
        Text(ampm(time), maxLines = 1, style = ts(14.sp, if (on) W7 else W6, when { dim -> G.InkSoft; bad -> G.Red; on -> G.Accent; else -> G.Ink }, tnum = true))
    }
}

/** 카드 맨 위 제목 칸(테두리 없이 크게, 빈 채로 저장하려 할 때만 빨간 테두리). */
@Composable
private fun CardTitle(value: String, onChange: (String) -> Unit, placeholder: String, error: Boolean, focus: FocusRequester, onDone: () -> Unit) {
    val border by animateColorAsState(if (error) G.Red else Color.Transparent, tween(150), label = "ct")
    val shape = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp)
    BasicTextField(
        value = value,
        onValueChange = { onChange(it.replace("\n", " ").take(TITLE_MAX)) },
        textStyle = ts(17.sp, W7),
        cursorBrush = SolidColor(G.Accent),
        singleLine = true,
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = Modifier.fillMaxWidth().focusRequester(focus),
        decorationBox = { inner ->
            Box(
                Modifier.fillMaxWidth().height(50.dp).border(1.5.dp, border, shape).padding(horizontal = 16.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                if (value.isEmpty()) Text(placeholder, style = ts(17.sp, W6, if (error) G.Red else Color(0xFFC3C3C9)))
                inner()
            }
        },
    )
}

private fun dateText(d: LocalDate) = "${d.monthValue}월 ${d.dayOfMonth}일 (${DAYS_KO[d.dow]})"

/** "HH:mm" → 분 */
private fun mins(t: String): Int = (t.substringBefore(':').toIntOrNull() ?: 0) * 60 + (t.substringAfter(':', "0").toIntOrNull() ?: 0)

/** "HH:mm" + n분(그날 23:59 까지) */
private fun addMin(t: String, n: Int): String { val v = (mins(t) + n).coerceIn(0, 23 * 60 + 59); return "%02d:%02d".format(v / 60, v % 60) }

/** 날짜 고르기: 안드로이드 기본 달력(흰 바탕 · 우리 보라색). min~max 밖은 못 고름. */
@Composable
private fun DatePop(label: String, init: LocalDate, min: LocalDate? = null, max: LocalDate? = null, onDismiss: () -> Unit, onPick: (LocalDate) -> Unit) {
    val st = rememberDatePickerState(
        initialSelectedDateMillis = init.utcMillis(),
        selectableDates = object : SelectableDates {
            override fun isSelectableDate(utcTimeMillis: Long): Boolean {
                val d = utcDate(utcTimeMillis)
                return (min == null || d >= min) && (max == null || d <= max)
            }
        },
    )
    val colors = DatePickerDefaults.colors(
        containerColor = Color.White,
        titleContentColor = G.InkSoft,
        headlineContentColor = G.Ink,
        selectedDayContainerColor = G.Accent,
        selectedDayContentColor = Color.White,
        todayDateBorderColor = G.Accent,
        todayContentColor = G.Accent,
        selectedYearContainerColor = G.Accent,
        selectedYearContentColor = Color.White,
        currentYearContentColor = G.Accent,
        dividerColor = G.LineSoft,
    )
    val sel = st.selectedDateMillis?.let { utcDate(it) }
    DatePickerDialog(
        onDismissRequest = onDismiss,
        confirmButton = {
            TextButton(onClick = { sel?.let(onPick) ?: onDismiss() }) { Text("확인", style = ts(15.sp, W7, G.Accent)) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("취소", style = ts(15.sp, W6, G.InkSoft)) } },
        colors = colors,
        tonalElevation = 0.dp,
    ) {
        DatePicker(
            state = st,
            colors = colors,
            title = { Text(label, style = ts(14.sp, W6, G.InkSoft), modifier = Modifier.padding(start = 24.dp, end = 12.dp, top = 16.dp)) },
            headline = {
                Text(sel?.let { dateText(it) } ?: "날짜를 골라 주세요", style = ts(26.sp, W6, G.Ink), maxLines = 1,
                    modifier = Modifier.padding(start = 24.dp, end = 12.dp, bottom = 12.dp))
            },
        )
    }
}

// =====================================================================
// 일정 입력창
// =====================================================================

@Composable
fun EventSheet(req: EditorReq, onClose: () -> Unit, onOpenLunar: (String) -> Unit) {
    val haptic = LocalHapticFeedback.current
    val ctx = LocalContext.current
    // 일정을 바로 고치거나(홈에서 누름) 새로 넣을 때는 목록 없이 곧장 편집 화면
    val direct = remember(req) { req.id != null || req.add || req.end != null || Store.cal.occ(req.date).isEmpty() }
    val sheetCloser = remember { arrayOfNulls<() -> Unit>(1) }
    var busy by remember { mutableStateOf(false) }   // 두 번 눌러 두 번 열리지 않게
    // 편집 화면(새 창)에서 저장·삭제하고 돌아오면 목록 창도 닫음, ✕·뒤로면 목록 그대로
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        busy = false
        if (r.resultCode == Activity.RESULT_OK) sheetCloser[0]?.invoke() ?: onClose()
    }
    fun open(r: EditorReq) { if (!busy) { busy = true; launcher.launch(EditActivity.intent(ctx, r)) } }
    if (direct) {
        LaunchedEffect(req) { launcher.launch(EditActivity.intent(ctx, req)); onClose() }
        return
    }

    val list = remember(Store.events, Store.lunar, req.date) { dayOrder(req.date, Store.cal, Store.holidays) }   // 캘린더 칸과 같은 순서
    Sheet(onDismiss = onClose) { close ->
        sheetCloser[0] = close
        // 머리: 큰 날짜 + 요일 · 일정 수 · 음력, 오른쪽 +
        DayHead(req.date, list.size, null, showAdd = true) {
            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); open(req.copy(id = null, add = true, end = null))
        }
        // 그날 일정 2열 카드 — 누르면 편집 화면(새 창), 음력은 음력 창
        DayCards(list, req.date) { o ->
            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
            if (o.isLunar) onOpenLunar(o.id) else open(req.copy(id = o.id, add = false, end = null))
        }
    }
}

/** 일정 고치기·새 일정 화면(EditActivity 안). onDone(true) = 저장·삭제함, false = 그냥 닫음. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun EventEditor(req: EditorReq, onDone: (Boolean) -> Unit) {
    val haptic = LocalHapticFeedback.current
    val editId = req.id
    val found = remember(editId) { editId?.let { Store.findEvent(it) } }
    val base = found?.first ?: req.date
    // 입력값
    var title by remember { mutableStateOf(found?.second?.title ?: "") }
    var color by remember { mutableStateOf(found?.second?.color ?: "") }
    var time by remember { mutableStateOf(found?.second?.time ?: "") }
    var end by remember { mutableStateOf(found?.second?.end?.takeIf { it.isNotEmpty() }?.let { LocalDate.parse(it) } ?: req.end.takeIf { editId == null }) }
    var repeat by remember { mutableStateOf(found?.second?.repeat ?: "") }
    var days by remember { mutableStateOf(found?.second?.days?.toSet() ?: emptySet()) }
    var alarm by remember { mutableStateOf(found?.second?.alarm ?: false) }
    var before by remember { mutableStateOf(found?.second?.before ?: 0) }
    var titleErr by remember { mutableStateOf(false) }
    var memo by remember { mutableStateOf(found?.second?.memo ?: "") }
    var alOpen by remember { mutableStateOf(false) }   // 알림 고르기 펼침
    var pop by remember { mutableStateOf(0) }   // 따로 뜨는 창: 2 기간(날짜)
    var popEnd by remember { mutableStateOf(false) }   // 기간 창을 끝 날짜부터 고르기로 열었는지
    var lastTime by remember { mutableStateOf(time.ifEmpty { "09:00" }) }   // 시작 시간(하루 종일을 꺼도 이 시간으로)
    var etime by remember { mutableStateOf(found?.second?.etime?.takeIf { it.isNotEmpty() } ?: addMin(time.ifEmpty { "09:00" }, 60)) }   // 끝 시간
    var startD by remember { mutableStateOf(base) }   // 시작 날짜(기간 창에서 바꿀 수 있음)
    var which by remember { mutableStateOf(0) }   // 돌림판: 0 닫힘 · 1 시작 시간 · 2 끝 시간
    var repOpen by remember { mutableStateOf(false) }   // 반복 고르기 펼침
    val fm = LocalFocusManager.current
    val focus = remember { FocusRequester() }
    var done by remember { mutableStateOf(false) }
    fun finish(changed: Boolean) { if (!done) { done = true; fm.clearFocus(); onDone(changed) } }

    // 새 일정이면 바로 제목 입력
    LaunchedEffect(Unit) { if (editId == null) { delay(250); runCatching { focus.requestFocus() } } }

    fun save() {
        val t = time
        if (title.isBlank()) { titleErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
        val ev = Ev(
            id = editId ?: newId(), title = title, color = color, time = t,
            repeat = if (end != null) "" else repeat,
            days = if (end == null && repeat == "weekly") days.ifEmpty { setOf(startD.dow) }.sorted() else emptyList(),
            end = end?.toString() ?: "", alarm = alarm && t.isNotEmpty(), before = before,
            gid = found?.second?.gid ?: "",   // 구글 캘린더 일정이면 번호 그대로
            etime = if (t.isEmpty()) "" else etime,   // 맞지 않으면(하루짜리인데 시작보다 이름) 저장 때 빠짐
            memo = memo,
        )
        if (Store.upsertEvent(startD, ev)) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); finish(true) }
    }
    fun cancel() = finish(false)
    BackHandler { cancel() }

    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val imeBottom = WindowInsets.ime.asPaddingValues().calculateBottomPadding()
    // 메모를 쓰는 동안 키보드가 올라오면 화면도 같이 올라가 메모 칸이 키보드 위에 보이게
    val memoView = remember { BringIntoViewRequester() }
    var memoFocus by remember { mutableStateOf(false) }
    LaunchedEffect(memoFocus, imeBottom) { if (memoFocus && imeBottom > 0.dp) memoView.bringIntoView() }
    Column(
        // 키보드 높이만큼 보이는 칸 자체를 줄임(내용만 늘리면 키보드에 가려짐)
        Modifier.fillMaxSize().background(FormBg).padding(bottom = imeBottom).verticalScroll(rememberScrollState())
            .padding(start = 12.dp, end = 12.dp, top = statusTop + 8.dp, bottom = 16.dp + (navBottom - imeBottom).coerceAtLeast(0.dp)),
    ) {
                // 맨 위: ✕(카드 목록으로) · 저장
        Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.offset(x = (-10).dp).size(38.dp).clip(CircleShape).press { fm.clearFocus(); cancel() }, contentAlignment = Alignment.Center) {
                Icon(Ico.Close, "닫기", tint = G.Ink, modifier = Modifier.size(19.dp))
            }
            Spacer(Modifier.weight(1f))
            Box(Modifier.height(32.dp).clip(RoundedCornerShape(16.dp)).background(G.Accent).press { fm.clearFocus(); save() }.padding(horizontal = 15.dp), contentAlignment = Alignment.Center) {
                Text("저장", style = ts(14.sp, W7, Color.White))
            }
        }
        // 날짜(작은 회색 글씨)
        val tail = end?.let { (if (it.year == startD.year && it.monthValue == startD.monthValue) "${it.dayOfMonth}일" else "${it.monthValue}월 ${it.dayOfMonth}일") + " (${DAYS_KO[it.dow]})" }
        Text(
            dateText(startD) + (tail?.let { " ~ $it" } ?: ""),
            style = ts(12.sp, W7, Color(0xFF8A8B91), tnum = true), modifier = Modifier.padding(start = 6.dp, bottom = 6.dp),
        )
        // ① 제목 · 색
        FCard {
            CardTitle(title, { title = it; titleErr = false }, if (titleErr) "제목을 입력해 주세요" else "제목 추가", titleErr, focus) { fm.clearFocus() }
            FLine()
            ColorRow(color, dot = 26.dp, pad = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 14.dp)) { color = it }
        }

        // ② 하루 종일 · 시작 · 끝(시간 칩을 누르면 그 줄 아래 돌림판)
        val allDay = time.isEmpty()
        fun setStart(t: String) {   // 시작을 옮기면 끝도 같은 만큼(하루짜리일 때)
            val d = mins(etime) - mins(lastTime)
            if (end == null && d > 0) etime = addMin(t, d)
            lastTime = t
            if (time.isNotEmpty()) time = t
        }
        val badEnd = !allDay && end == null && etime <= lastTime
        // 시간 칩 너비 = 아래 돌림판의 분 칸 너비(카드 안 여백 12·12, 칸 사이 8 · ':' 16)
        BoxWithConstraints(Modifier.fillMaxWidth()) {
            val chipW = (maxWidth - 24.dp - 8.dp - 16.dp) / 3
            FCard {
                FRow("하루 종일", onClick = { time = if (allDay) lastTime else ""; which = 0; alOpen = false }) {
                    Switch(allDay, { on -> time = if (on) "" else lastTime; which = 0; if (on) alOpen = false }, small = true)
                }
                FLine()
                FRow("일정 시작", value = dateText(startD), onClick = { popEnd = false; pop = 2 }) {
                    // 하루 종일이어도 칩은 흐리게 남겨 둠 · 누르면 하루 종일을 끄고 돌림판
                    TimeChip(lastTime, !allDay && which == 1, false, dim = allDay, width = chipW) { if (allDay) { time = lastTime; which = 1 } else which = if (which == 1) 0 else 1 }
                }
                AnimatedVisibility(!allDay && which == 1, enter = expandVertically(tween(200)) + fadeIn(tween(200)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                    Box(Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, bottom = 12.dp)) { InlineTime(lastTime) { setStart(it) } }
                }
                FLine()
                FRow("일정 끝", value = dateText(end ?: startD), onClick = { popEnd = true; pop = 2 }) {
                    TimeChip(etime, !allDay && which == 2, badEnd, dim = allDay, width = chipW) { if (allDay) { time = lastTime; which = 2 } else which = if (which == 2) 0 else 2 }
                }
                AnimatedVisibility(!allDay && which == 2, enter = expandVertically(tween(200)) + fadeIn(tween(200)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                    Box(Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, bottom = 12.dp)) { InlineTime(etime) { etime = it } }
                }
            }
        }
        if (badEnd) Text("끝 시간이 시작보다 빨라요 · 이대로 저장하면 끝 시간은 빠져요", style = ts(12.sp, W5, G.Red), modifier = Modifier.padding(start = 6.dp, bottom = 10.dp))

        // ③ 알림 · 반복
        FCard {
            FRow("알림", value = if (!allDay && alarm) beforeText(before) else "없음", chevron = true, open = alOpen && !allDay, enabled = !allDay, onClick = { alOpen = !alOpen })
            AnimatedVisibility(alOpen && !allDay, enter = expandVertically(tween(200)) + fadeIn(tween(200)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                AlarmInline(alarm, before, Modifier.padding(start = 12.dp, end = 12.dp, bottom = 12.dp)) { a, b -> alarm = a; before = b }
            }
            FLine()
            FRow(
                "일정 반복", value = if (end != null) "기간 일정은 반복 안 함" else repeatLabel(repeat, days.ifEmpty { setOf(startD.dow) }),
                chevron = true, open = repOpen, enabled = end == null, onClick = { repOpen = !repOpen },
            )
            AnimatedVisibility(repOpen && end == null, enter = expandVertically(tween(200)) + fadeIn(tween(200)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                RepeatInline(startD, repeat, days, start = 12.dp, end = 12.dp) { r, d -> repeat = r; days = d }
            }
        }

        // ④ 메모(여러 줄)
        FCard(Modifier.bringIntoViewRequester(memoView)) {
            Text("메모", style = ts(15.sp, W6), modifier = Modifier.padding(start = 16.dp, top = 13.dp))
            BasicTextField(
                value = memo,
                onValueChange = { memo = it.take(MEMO_MAX) },
                textStyle = ts(15.sp, W5, lineHeight = 22.sp),
                cursorBrush = SolidColor(G.Accent),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Default),
                modifier = Modifier.fillMaxWidth().onFocusChanged { memoFocus = it.isFocused },
                decorationBox = { inner ->
                    Box(Modifier.fillMaxWidth().heightIn(min = 66.dp).padding(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 14.dp)) {
                        if (memo.isEmpty()) Text("메모 추가", style = ts(15.sp, W5, Color(0xFFC3C3C9), lineHeight = 22.sp))
                        inner()
                    }
                },
            )
        }

        // ⑤ 고칠 때만: 일정 삭제
        if (editId != null) {
            FCard {
                FRow("일정 삭제", tint = G.Red, center = true, onClick = {
                    fm.clearFocus()
                    editId?.let { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.deleteEvent(it) }; finish(true)
                })
            }
        }
    }

    when (pop) {
        2 -> if (popEnd) DatePop("끝 날짜", end ?: startD, startD, startD.plusDays(MAX_SPAN_DAYS - 1L), onDismiss = { pop = 0 }) { d ->
            end = if (d > startD) d else null   // 시작과 같은 날이면 하루짜리
            if (end != null) repeat = ""
            pop = 0
        } else DatePop("시작 날짜", startD, onDismiss = { pop = 0 }) { d ->
            val span = end?.let { ChronoUnit.DAYS.between(startD, it) }   // 기간이면 길이를 그대로 두고 함께 옮김
            startD = d; end = span?.let { d.plusDays(it) }
            pop = 0
        }
    }
}

// =====================================================================
// 음력 일정 창: 위는 내 음력 일정 카드(누르면 아래에서 고치기 · + 새 음력 일정),
// 아래는 일정 편집 화면과 같은 회색 바탕 + 흰 카드(제목·색 / 음력 날짜·다음 양력·일정 반복 / 일정 삭제)
// =====================================================================

/** 음력 일정 창 열기: 일정 편집처럼 따로 뜨는 새 화면(EditActivity)으로 — 아래 창처럼 끌려 내려가지 않게. */
@Composable
fun LunarSheet(openId: String, onClose: () -> Unit) {
    val ctx = LocalContext.current
    LaunchedEffect(openId) { ctx.startActivity(EditActivity.lunarIntent(ctx, openId)); onClose() }
}

/** 음력 일정 화면(EditActivity 안). onDone(true) = 저장·삭제함, false = 그냥 닫음. */
@Composable
fun LunarEditor(openId: String, onDone: (Boolean) -> Unit) {
    val haptic = LocalHapticFeedback.current
    val fm = LocalFocusManager.current
    var editId by remember { mutableStateOf(openId.ifEmpty { null }) }
    val found = remember(editId, Store.lunar) { Store.lunar.firstOrNull { it.id == editId } }
    var title by remember(editId) { mutableStateOf(found?.title ?: "") }
    var color by remember(editId) { mutableStateOf(found?.color ?: "") }
    var lm by remember(editId) { mutableStateOf(found?.lm?.toString() ?: "") }
    var ld by remember(editId) { mutableStateOf(found?.ld?.toString() ?: "") }
    var yearly by remember(editId) { mutableStateOf(found?.yearly ?: true) }
    var titleErr by remember(editId) { mutableStateOf(false) }
    var dateErr by remember(editId) { mutableStateOf(false) }
    var repOpen by remember { mutableStateOf(true) }
    val focus = remember { FocusRequester() }
    val m = lm.toIntOrNull()?.takeIf { it in 1..12 }
    val d = ld.toIntOrNull()?.takeIf { it in 1..30 }
    val today = LocalDate.now()
    val next = remember(m, d) { if (m != null && d != null) Store.table?.next(m, d, today) else null }

    var done by remember { mutableStateOf(false) }
    fun finish(changed: Boolean) { if (!done) { done = true; fm.clearFocus(); onDone(changed) } }
    BackHandler { finish(false) }
    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val imeBottom = WindowInsets.ime.asPaddingValues().calculateBottomPadding()

    Column(
        // 일정 편집 화면과 같게: 키보드 높이만큼 보이는 칸을 줄이고 안에서 스크롤
        Modifier.fillMaxSize().background(FormBg).padding(bottom = imeBottom).verticalScroll(rememberScrollState())
            .padding(start = 12.dp, end = 12.dp, top = statusTop + 8.dp, bottom = 16.dp + (navBottom - imeBottom).coerceAtLeast(0.dp)),
    ) {
        fun save() {
            fm.clearFocus()
            if (title.isBlank()) { titleErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            if (m == null || d == null) { dateErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            val keepLy = found != null && !found.yearly && found.lm == m && found.ld == d
            val ly = when {
                yearly -> 0
                keepLy -> found!!.ly
                else -> next?.second ?: Store.table?.lunarOf(today)?.y ?: today.year
            }
            val id = editId ?: newId()
            // 저장해도 창은 그대로: 저장한 카드를 고치는 중으로 둠
            if (Store.upsertLunar(LunarEv(id, title, color, m, d, yearly, ly))) {
                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); editId = id
            }
        }

        // 맨 위: ✕ · 저장(일정 편집 화면과 같게)
        Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.offset(x = (-10).dp).size(38.dp).clip(CircleShape).press { finish(false) }, contentAlignment = Alignment.Center) {
                Icon(Ico.Close, "닫기", tint = G.Ink, modifier = Modifier.size(19.dp))
            }
            Spacer(Modifier.weight(1f))
            Box(Modifier.height(32.dp).clip(RoundedCornerShape(16.dp)).background(G.Accent).press { save() }.padding(horizontal = 15.dp), contentAlignment = Alignment.Center) {
                Text("저장", style = ts(14.sp, W7, Color.White))
            }
        }
        Text("음력 일정", style = ts(12.sp, W7, Color(0xFF8A8B91)), modifier = Modifier.padding(start = 6.dp, bottom = 6.dp))

        // ① 내 음력 일정 카드(2열) + 새 음력 일정
        val cards: List<LunarEv?> = Store.lunar + listOf(null)
        Column(Modifier.padding(bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            cards.chunked(2).forEach { pair ->
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    pair.forEach { e ->
                        val mod = Modifier.weight(1f).fillMaxHeight()
                        if (e == null) LunarAddCard(mod) { fm.clearFocus(); editId = null }
                        else LunarCard(e, e.id == editId, today, mod) { fm.clearFocus(); editId = if (editId == e.id) null else e.id }
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }

        // ② 제목 · 색
        FCard {
            CardTitle(title, { title = it; titleErr = false }, if (titleErr) "제목을 입력해 주세요" else "음력 일정 제목 (예: 할머니 생신)", titleErr, focus) { fm.clearFocus() }
            FLine()
            ColorRow(color, dot = 26.dp, pad = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 14.dp)) { color = it }
        }

        // ③ 음력 날짜 · 다음 양력 · 일정 반복
        FCard {
            FRow("음력 날짜") {
                LunarNum(lm, { lm = it; dateErr = false }, "월", dateErr && m == null)
                LunarNum(ld, { ld = it; dateErr = false }, "일", dateErr && d == null)
            }
            FLine()
            FRow("다음 양력", value = next?.first?.let { k -> "${k.year}년 ${k.monthValue}월 ${k.dayOfMonth}일 (${DAYS_KO[k.dow]})" } ?: "—")
            FLine()
            FRow("일정 반복", value = if (yearly) "매년" else "안 함", chevron = true, open = repOpen, onClick = { repOpen = !repOpen })
            AnimatedVisibility(repOpen, enter = expandVertically(tween(200)) + fadeIn(tween(200)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                SlideSeg(listOf("안 함", "매년"), if (yearly) 1 else 0, 2, 32.dp, Modifier.padding(start = 12.dp, end = 12.dp, bottom = 12.dp)) { yearly = it == 1 }
            }
        }

        // ④ 고칠 때만: 일정 삭제
        if (editId != null) {
            FCard {
                FRow("일정 삭제", tint = G.Red, center = true, onClick = {
                    fm.clearFocus()
                    // 지워도 창은 그대로: 아래는 새 음력 일정 입력으로
                    editId?.let { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.deleteLunar(it) }
                    editId = null
                })
            }
        }
    }
}

/** 음력 일정 카드(그날 일정 카드와 같은 모양): 위 달+음력 날짜, 가운데 제목, 아래 매년·다음 양력. 고치는 중이면 보라 테두리. */
@Composable
private fun LunarCard(e: LunarEv, editing: Boolean, today: LocalDate, modifier: Modifier, onClick: () -> Unit) {
    val c = evColor(e.color)
    val shape = RoundedCornerShape(16.dp)
    val sub = if (e.yearly) {
        val k = remember(e.lm, e.ld, today) { Store.table?.next(e.lm, e.ld, today)?.first }
        "매년" + (k?.let { " · 다음 ${it.monthValue}.${it.dayOfMonth}" } ?: "")
    } else "한 번"
    Box(modifier) {
        Column(
            Modifier.fillMaxSize().heightIn(min = 104.dp).press(onClick = onClick).clip(shape)
                .then(
                    if (c.brush != null) Modifier.background(Color.White).background(c.brush, alpha = 0.3f)
                    else Modifier.background(lerp(Color.White, c.cb, 0.3f)),
                )
                .then(if (editing) Modifier.border(2.dp, G.Accent, shape) else Modifier)
                .padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Ico.Moon, null, tint = c.cf, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(5.dp))
                Text("음력 ${e.lm}.${e.ld}", style = ts(12.sp, W7, c.cf, tnum = true), maxLines = 1)
            }
            Spacer(Modifier.height(6.dp))
            Text(e.title, style = ts(15.5.sp, W7, Color(0xFF1D1D22), spacing = (-0.02).em, lineHeight = 20.sp), maxLines = 2, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.weight(1f))
            Spacer(Modifier.height(6.dp))
            Text(sub, style = ts(12.sp, W6, c.cf, tnum = true), maxLines = 1, modifier = Modifier.alpha(0.75f))
        }
        if (editing) {
            Box(
                Modifier.align(Alignment.TopEnd).padding(top = 10.dp, end = 10.dp).clip(RoundedCornerShape(6.dp)).background(G.Accent)
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            ) { Text("고치는 중", style = ts(10.5.sp, W7, Color.White)) }
        }
    }
}

/** 점선 카드: + 새 음력 일정. */
@Composable
private fun LunarAddCard(modifier: Modifier, onClick: () -> Unit) {
    val line = Color(0xFFCFCFD6)
    Column(
        modifier.heightIn(min = 104.dp).press(onClick = onClick).clip(RoundedCornerShape(16.dp)).background(Color.White)
            .drawBehind {
                val w = 1.5.dp.toPx()
                drawRoundRect(
                    line, topLeft = Offset(w / 2, w / 2), size = Size(size.width - w, size.height - w),
                    cornerRadius = CornerRadius(16.dp.toPx() - w / 2),
                    style = Stroke(width = w, pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 3.dp.toPx()))),
                )
            },
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(Ico.Plus, null, tint = G.InkSoft, modifier = Modifier.size(16.dp))
        Spacer(Modifier.height(4.dp))
        Text("새 음력 일정", style = ts(14.sp, W7, G.InkSoft))
    }
}

/** 음력 월·일 회색 칸(시간 칸과 같은 모양): 숫자 입력 + 단위. */
@Composable
private fun LunarNum(value: String, onChange: (String) -> Unit, unit: String, error: Boolean) {
    val shape = RoundedCornerShape(8.dp)
    Row(
        Modifier.padding(start = 8.dp).height(30.dp).clip(shape).background(G.Surface2)
            .then(if (error) Modifier.border(1.5.dp, G.Red, shape) else Modifier)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        BasicTextField(
            value = value,
            onValueChange = { onChange(it.filter(Char::isDigit).take(2)) },
            singleLine = true,
            textStyle = ts(14.sp, W6, tnum = true).copy(textAlign = TextAlign.End),
            cursorBrush = SolidColor(G.Accent),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Next),
            modifier = Modifier.width(20.dp),
        )
        Text(unit, style = ts(14.sp, W6, G.InkSoft), modifier = Modifier.padding(start = 1.dp))
    }
}

// =====================================================================
// 내 계정(프로필 누르면): 이름 · 이메일 · 동기화 · 로그아웃
// =====================================================================

/** 동그란 프로필 사진(없으면 이름 첫 글자). */
@Composable
fun ProfilePhoto(size: androidx.compose.ui.unit.Dp) {
    val acc = Cloud.account
    val img = Cloud.photo
    val m = Modifier.size(size).clip(CircleShape)
    if (img != null) {
        Image(img, contentDescription = "프로필", contentScale = ContentScale.Crop, modifier = m)
    } else {
        Box(m.background(androidx.compose.ui.graphics.Brush.linearGradient(listOf(Color(0xFFB9A6FF), Color(0xFF8B6DFF)))), contentAlignment = Alignment.Center) {
            Text((acc?.name?.ifEmpty { acc.email } ?: "?").take(1).uppercase(), style = ts((size.value * 0.4f).sp, W7, Color.White))
        }
    }
}

@Composable
fun AccountSheet(onClose: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val acc = Cloud.account
    Sheet(onDismiss = onClose) { close ->
        SheetHead("내 계정", close)
        Row(Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            ProfilePhoto(52.dp)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text(acc?.name?.ifEmpty { "구글 계정" } ?: "로그인 안 됨", style = ts(17.sp, W7), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(2.dp))
                Text(acc?.email ?: "", style = ts(13.sp, W5, G.InkSoft), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        // 동기화: 회색 틀 5:5(왼쪽 글씨, 오른쪽 상태)
        val st = Cloud.sync
        val (txt, col) = when (st) {
            is Cloud.Sync.Idle -> "곧 맞춰요" to G.InkSoft
            is Cloud.Sync.Busy -> "맞추는 중…" to G.Accent
            is Cloud.Sync.Ok -> "${st.at}에 맞췄어요" to G.Ink
            is Cloud.Sync.Error -> st.msg to G.Red
        }
        Seg("PC와 일정 맞추기", true) {
            Box(Modifier.weight(1f).height(36.dp).whiteBox().clickable { scope.launch { Cloud.syncNow() } }, contentAlignment = Alignment.Center) {
                Text(txt, style = ts(14.sp, W6, col, tnum = true), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(horizontal = 8.dp))
            }
        }
        Spacer(Modifier.height(8.dp))
        Text("PC 프로그램 · 웹 캘린더와 같은 계정이면 일정이 자동으로 같아져요. 상태 칸을 누르면 바로 맞춰요.",
            style = ts(12.5.sp, W5, G.InkFaint), modifier = Modifier.padding(horizontal = 4.dp))
        // 구글 캘린더 일정 가져오기(한 번 복사하고 끝)
        val act = ctx as? android.app.Activity
        val gst = GImporter.state
        val launcher = androidx.activity.compose.rememberLauncherForActivityResult(
            androidx.activity.result.contract.ActivityResultContracts.StartIntentSenderForResult()
        ) { r -> if (act != null) scope.launch { GImporter.onResult(act, r.resultCode == android.app.Activity.RESULT_OK, r.data) } }
        Spacer(Modifier.height(14.dp))
        Pill(
            when (gst) {
                GImporter.St.Wait -> "구글 허락 기다리는 중…"
                GImporter.St.Busy -> "구글 일정 가져오는 중…"
                else -> "구글 캘린더 일정 가져오기"
            },
            modifier = Modifier.fillMaxWidth(), height = 42.dp,
            enabled = act != null && gst != GImporter.St.Busy,
        ) {
            if (act != null) scope.launch {
                GImporter.start(act) { sender -> launcher.launch(androidx.activity.result.IntentSenderRequest.Builder(sender).build()) }
            }
        }
        val (gmsg, gcol) = when (gst) {
            is GImporter.St.Done -> (if (gst.n > 0) "구글 일정 ${gst.n}개를 가져왔어요" else "새로 가져올 구글 일정이 없어요") to G.Ink
            is GImporter.St.Error -> gst.msg to G.Red
            else -> "구글 기본 캘린더의 일정(1년 전부터)을 한 번 복사해 와요. 그 뒤로는 구글과 연결되지 않아요." to G.InkFaint
        }
        Spacer(Modifier.height(8.dp))
        Text(gmsg, style = ts(12.5.sp, W5, gcol), modifier = Modifier.padding(horizontal = 4.dp))
        Row(Modifier.fillMaxWidth().padding(top = 18.dp), verticalAlignment = Alignment.CenterVertically) {
            Pill("로그아웃", danger = true, height = 42.dp) { scope.launch { Cloud.signOut(ctx); close() } }
            Spacer(Modifier.weight(1f))
            Pill("닫기", height = 42.dp, onClick = close)
        }
    }
}
