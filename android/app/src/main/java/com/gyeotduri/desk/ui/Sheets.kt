@file:OptIn(ExperimentalMaterial3Api::class)

package com.gyeotduri.desk.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.BEFORES
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.core.COLORS
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.Ev
import com.gyeotduri.desk.core.LunarEv
import com.gyeotduri.desk.core.TITLE_MAX
import com.gyeotduri.desk.core.beforeText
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

/** 일정 입력창 열기: 그날(date), 고칠 일정 id(없으면 새 일정), end = 칸을 끌어 고른 기간의 끝날. */
data class EditorReq(val date: LocalDate, val id: String?, val end: LocalDate? = null)

private fun LocalDate.utcMillis() = atStartOfDay().toInstant(ZoneOffset.UTC).toEpochMilli()
private fun utcDate(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneOffset.UTC).toLocalDate()
private fun dateLabel(d: LocalDate) = "${d.monthValue}월 ${d.dayOfMonth}일 (${DAYS_KO[d.dow]})"

/** 아래에서 올라오는 창(흰 바탕 · 손잡이). 데스크톱 말풍선 입력창과 같은 내용. */
@Composable
private fun Sheet(onDismiss: () -> Unit, content: @Composable ColumnScope.(close: () -> Unit) -> Unit) {
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val close: () -> Unit = { scope.launch { state.hide() }.invokeOnCompletion { onDismiss() } }
    ModalBottomSheet(
        onDismissRequest = onDismiss, sheetState = state, containerColor = Color.White, tonalElevation = 0.dp,
        shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp),
        dragHandle = { Box(Modifier.padding(top = 8.dp, bottom = 6.dp).size(36.dp, 5.dp).clip(CircleShape).background(G.Line)) },
    ) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(start = 20.dp, end = 20.dp, bottom = 16.dp)) {
            content(close)
        }
    }
}

@Composable
private fun SheetHead(title: String, onClose: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, style = ts(15.sp, W7, G.Accent), modifier = Modifier.weight(1f))
        Box(Modifier.size(32.dp).clip(RoundedCornerShape(9.dp)).press(onClick = onClose), contentAlignment = Alignment.Center) {
            Icon(Ico.Close, "닫기", tint = G.InkSoft, modifier = Modifier.size(18.dp))
        }
    }
}

/** 그날 일정 목록 한 줄(누르면 고치기, 오른쪽 휴지통 = 바로 삭제). */
@Composable
private fun ListRow(color: String, title: String, right: String, editing: Boolean, onClick: () -> Unit, onDelete: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(42.dp).clip(RoundedCornerShape(10.dp))
            .background(if (editing) G.Surface2 else Color.Transparent)
            .clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick)
            .padding(start = 10.dp, end = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        ColorDot(color)
        Spacer(Modifier.width(10.dp))
        Text(title, style = ts(15.sp, W6), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        if (right.isNotEmpty()) Text(right, style = ts(13.sp, W6, G.InkSoft, tnum = true), modifier = Modifier.padding(start = 6.dp))
        Box(Modifier.size(36.dp).clip(RoundedCornerShape(9.dp)).press(onClick = onDelete), contentAlignment = Alignment.Center) {
            Icon(Ico.Trash, "삭제", tint = G.Red, modifier = Modifier.size(18.dp))
        }
    }
}

/** 목록 아래 '+ 새 일정 추가' 줄(목록 한 줄과 같은 높이 · 같은 왼쪽 선). */
@Composable
private fun AddRow(onClick: () -> Unit) {
    val src = remember { MutableInteractionSource() }
    val pressed by src.collectIsPressedAsState()
    Row(
        Modifier.fillMaxWidth().height(42.dp).clip(RoundedCornerShape(10.dp))
            .background(if (pressed) G.Surface2 else Color.Transparent)
            .clickable(src, indication = null, onClick = onClick)
            .padding(start = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Ico.Plus, null, tint = G.Accent, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(7.dp))
        Text("새 일정 추가", style = ts(15.sp, W6, G.Accent))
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
private fun ColorRow(sel: String, onPick: (String) -> Unit) {
    val haptic = LocalHapticFeedback.current
    Row(Modifier.fillMaxWidth().padding(horizontal = 2.dp, vertical = 14.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        for (name in COLORS) {
            val c = evColor(name)
            val on = name == sel
            Box(
                Modifier.size(32.dp)
                    .then(if (on) Modifier.border(1.5.dp, c.cf, CircleShape) else Modifier)
                    .padding(if (on) 3.5.dp else 2.dp)
                    .clip(CircleShape)
                    .then(if (name == "prism") Modifier.background(PRISM_DOT) else Modifier.background(c.cb).border(1.5.dp, c.cf, CircleShape))
                    .clickable(remember { MutableInteractionSource() }, indication = null) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onPick(name) },
                contentAlignment = Alignment.Center,
            ) {
                if (on) Icon(Ico.Check, COLOR_NAMES[name], tint = if (name == "prism") Color.White else c.cf, modifier = Modifier.size(16.dp))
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

@Composable
private fun Foot(canDelete: Boolean, onDelete: () -> Unit, onCancel: () -> Unit, onSave: () -> Unit) {
    Row(Modifier.fillMaxWidth().padding(top = 18.dp), verticalAlignment = Alignment.CenterVertically) {
        if (canDelete) Pill("삭제", danger = true, height = 42.dp, onClick = onDelete)
        Spacer(Modifier.weight(1f))
        Pill("취소", height = 42.dp, onClick = onCancel)
        Spacer(Modifier.width(8.dp))
        Pill("저장", primary = true, height = 42.dp, onClick = onSave)
    }
}

// =====================================================================
// 일정 입력창
// =====================================================================

@Composable
fun EventSheet(req: EditorReq, onClose: () -> Unit, onOpenLunar: (String) -> Unit) {
    val haptic = LocalHapticFeedback.current
    var editId by remember(req) { mutableStateOf(req.id) }
    val found = remember(editId, Store.events) { editId?.let { Store.findEvent(it) } }
    val base = found?.first ?: req.date
    // 입력값(고칠 일정이 바뀌면 다시 채움)
    var title by remember(editId) { mutableStateOf(found?.second?.title ?: "") }
    var color by remember(editId) { mutableStateOf(found?.second?.color ?: "") }
    var time by remember(editId) { mutableStateOf(TextFieldValue(found?.second?.time ?: "")) }
    var end by remember(editId) { mutableStateOf(found?.second?.end?.takeIf { it.isNotEmpty() }?.let { LocalDate.parse(it) } ?: req.end.takeIf { editId == null }) }
    var repeat by remember(editId) { mutableStateOf(found?.second?.repeat ?: "") }
    var days by remember(editId) { mutableStateOf(found?.second?.days?.toSet() ?: emptySet()) }
    var alarm by remember(editId) { mutableStateOf(found?.second?.alarm ?: false) }
    var before by remember(editId) { mutableStateOf(found?.second?.before ?: 0) }
    var multiOpen by remember(editId) { mutableStateOf(found?.second?.let { it.end.isNotEmpty() || it.repeat.isNotEmpty() } ?: false) }
    var titleErr by remember(editId) { mutableStateOf(false) }
    var timeErr by remember(editId) { mutableStateOf(false) }
    // '+ 새 일정 추가'를 누른 상태 — 일정이 없는 날이나 끌어서 고른 기간이면 처음부터
    var adding by remember(req) { mutableStateOf(req.id == null && (req.end != null || Store.cal.occ(req.date).isEmpty())) }
    val formOpen = editId != null || adding               // 입력칸은 일정을 고르거나 새로 추가할 때만 펼침
    var pickEnd by remember { mutableStateOf(false) }
    var beforeMenu by remember { mutableStateOf(false) }
    val focus = remember { FocusRequester() }
    val timeOk = normalizeTime(time.text)
    val timed = !timeOk.isNullOrEmpty()

    // 새 일정 추가를 누르면 바로 제목 입력
    LaunchedEffect(adding) { if (adding) { delay(250); runCatching { focus.requestFocus() } } }

    Sheet(onDismiss = onClose) { close ->
        fun save() {
            val t = normalizeTime(time.text)
            if (t == null) { timeErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            if (title.isBlank()) { titleErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            val ev = Ev(
                id = editId ?: newId(), title = title, color = color, time = t,
                repeat = if (end != null) "" else repeat,
                days = if (end == null && repeat == "weekly") days.ifEmpty { setOf(base.dow) }.sorted() else emptyList(),
                end = end?.toString() ?: "", alarm = alarm && t.isNotEmpty(), before = before,
            )
            if (Store.upsertEvent(base, ev)) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); close() }
        }

        SheetHead(req.end?.let { e -> dateLabel(req.date) + " ~ " + (if (e.monthValue != req.date.monthValue) "${e.monthValue}월 " else "") + "${e.dayOfMonth}일" } ?: dateLabel(req.date), close)

        // 그날 일정(칸에 보이는 순서) — 누르면 고치기
        val list = remember(Store.events, Store.lunar, req.date) { Store.cal.occ(req.date) }
        if (list.isNotEmpty()) {
            Column {
                list.forEach { o ->
                    ListRow(
                        o.color, o.title, if (o.isLunar) "음력" else o.time, editing = !o.isLunar && o.id == editId,
                        onClick = { if (o.isLunar) onOpenLunar(o.id) else { adding = false; editId = if (editId == o.id) null else o.id } },
                        onDelete = {
                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            if (o.isLunar) Store.deleteLunar(o.id) else Store.deleteEvent(o.id)
                            if (o.id == editId) editId = null
                        },
                    )
                }
            }
        }

        // 새 일정 추가(새로 쓰는 중에는 숨김)
        AnimatedVisibility(!adding, enter = fadeIn(tween(150)) + expandVertically(tween(180)), exit = fadeOut(tween(100)) + shrinkVertically(tween(160))) {
            AddRow { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); editId = null; adding = true }
        }

        // 입력칸: 일정을 누르거나 새 일정 추가를 누르면 아래에서 더 올라옴
        AnimatedVisibility(formOpen, enter = expandVertically(tween(220)) + fadeIn(tween(220)), exit = shrinkVertically(tween(180)) + fadeOut(tween(120))) {
            Column(Modifier.padding(top = 10.dp)) {
                TitleField(title, { title = it; titleErr = false }, "일정 제목", titleErr, focus, ::save)
                ColorRow(color) { color = it }
                Box(Modifier.fillMaxWidth().height(1.dp).background(G.LineSoft))
                Spacer(Modifier.height(12.dp))

                // 시간 지정: 비워 두면 하루 종일(숫자만 쳐도 14:30 처럼)
                Seg("시간 지정", timed) {
                    BasicTextField(
                        value = time,
                        onValueChange = { v -> val s = timeDraft(v.text); time = TextFieldValue(s, TextRange(s.length)); timeErr = false },
                        singleLine = true,
                        textStyle = ts(15.sp, W6, tnum = true).copy(textAlign = TextAlign.Center),
                        cursorBrush = SolidColor(G.Accent),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Done),
                        modifier = Modifier.weight(1f).height(36.dp),
                        decorationBox = { inner ->
                            Box(Modifier.fillMaxWidth().height(36.dp).whiteBox(timeErr), contentAlignment = Alignment.Center) {
                                if (time.text.isEmpty()) Text("00:00", style = ts(15.sp, W5, G.InkFaint))
                                inner()
                            }
                        },
                    )
                }
                Spacer(Modifier.height(8.dp))

                // 다중 일정: 기간 · 반복 (누르면 펼침)
                val multiVal = when {
                    end != null -> "${end!!.monthValue}월 ${end!!.dayOfMonth}일까지"
                    repeat.isNotEmpty() -> ruleText(base, Ev("x", "x", repeat = repeat, days = days.ifEmpty { setOf(base.dow) }.toList()))
                    else -> "반복 안 함"
                }
                Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(11.dp)).background(G.Surface2).padding(3.dp)) {
                    Row(Modifier.fillMaxWidth().height(36.dp), verticalAlignment = Alignment.CenterVertically) {
                        Row(
                            Modifier.weight(1f).height(36.dp).clickable(remember { MutableInteractionSource() }, indication = null) { multiOpen = !multiOpen },
                            horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically,
                        ) {
                            val rot by animateFloatAsState(if (multiOpen) 180f else 0f, tween(150), label = "rot")
                            Text("다중 일정", style = ts(14.sp, W6, if (multiOpen || end != null || repeat.isNotEmpty()) G.Ink else G.InkSoft))
                            Icon(Ico.Down, null, tint = G.InkSoft, modifier = Modifier.padding(start = 3.dp).size(13.dp).rotate(rot))
                        }
                        Text(
                            multiVal, style = ts(14.sp, W6, if (end != null || repeat.isNotEmpty()) G.Accent else G.InkFaint),
                            textAlign = TextAlign.Center, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                        )
                    }
                    AnimatedVisibility(multiOpen, enter = expandVertically(tween(180)) + fadeIn(tween(180)), exit = shrinkVertically(tween(160)) + fadeOut(tween(120))) {
                        Column(Modifier.padding(top = 4.dp, bottom = 2.dp)) {
                            // 기간: '~ 까지'를 누르면 끝나는 날 고르기
                            Row(Modifier.fillMaxWidth().height(36.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text("기간", style = ts(14.sp, W6, if (end != null) G.Ink else G.InkSoft), textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
                                Box(Modifier.weight(1f).height(36.dp).whiteBox().clickable { pickEnd = true }, contentAlignment = Alignment.Center) {
                                    Text(
                                        end?.let { "~ ${it.monthValue}월 ${it.dayOfMonth}일까지" } ?: "~ 까지",
                                        style = ts(14.sp, if (end != null) W6 else W5, if (end != null) G.Ink else G.InkFaint),
                                    )
                                    if (end != null) {
                                        Box(Modifier.align(Alignment.CenterEnd).size(30.dp).clickable { end = null }, contentAlignment = Alignment.Center) {
                                            Icon(Ico.Close, "끝나는 날 지우기", tint = G.InkSoft, modifier = Modifier.size(13.dp))
                                        }
                                    }
                                }
                            }
                            Spacer(Modifier.height(4.dp))
                            // 반복(기간 일정은 반복 못 고름): 2 × 2
                            Column(Modifier.fillMaxWidth().whiteBox()) {
                                listOf(listOf("" to "반복 안 함", "weekly" to "매주"), listOf("monthly" to "매월", "yearly" to "매년")).forEachIndexed { ri, row ->
                                    if (ri == 1) Box(Modifier.fillMaxWidth().height(1.dp).background(G.LineSoft))
                                    Row(Modifier.fillMaxWidth().height(38.dp)) {
                                        row.forEachIndexed { ci, (v, label) ->
                                            if (ci == 1) Box(Modifier.width(1.dp).height(38.dp).background(G.LineSoft))
                                            val on = end == null && repeat == v
                                            Box(
                                                Modifier.weight(1f).height(38.dp).background(if (on) G.Accent.copy(alpha = 0.1f) else Color.Transparent)
                                                    .clickable(enabled = end == null) {
                                                        repeat = v
                                                        if (v == "weekly" && days.isEmpty()) days = setOf(base.dow)
                                                    },
                                                contentAlignment = Alignment.Center,
                                            ) {
                                                Text(label, style = ts(14.sp, W6, when { end != null -> G.InkFaint; on -> G.Accent; else -> G.InkSoft }))
                                            }
                                        }
                                    }
                                }
                            }
                            // 매주: 요일
                            AnimatedVisibility(end == null && repeat == "weekly") {
                                Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 8.dp, bottom = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                                    for (dd in listOf(1, 2, 3, 4, 5, 6, 0)) {
                                        val on = dd in days
                                        Box(
                                            Modifier.size(36.dp).clip(CircleShape).background(if (on) G.Accent else Color.White)
                                                .clickable {
                                                    val nd = if (on) days - dd else days + dd
                                                    if (nd.isNotEmpty()) days = nd
                                                },
                                            contentAlignment = Alignment.Center,
                                        ) {
                                            Text(DAYS_KO[dd], style = ts(14.sp, W6, when { on -> Color.White; dd == 0 -> G.Sun; dd == 6 -> G.Sat; else -> G.InkSoft }))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // 시간을 넣으면 알림 줄이 펼쳐짐
                AnimatedVisibility(timed) {
                    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Row(
                            Modifier.clickable(remember { MutableInteractionSource() }, indication = null) { alarm = !alarm }.padding(vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                Modifier.size(22.dp).clip(RoundedCornerShape(6.dp)).background(if (alarm) G.Accent else Color.White)
                                    .then(if (alarm) Modifier else Modifier.border(1.5.dp, G.Line, RoundedCornerShape(6.dp))),
                                contentAlignment = Alignment.Center,
                            ) { if (alarm) Icon(Ico.Check, null, tint = Color.White, modifier = Modifier.size(15.dp)) }
                            Spacer(Modifier.width(8.dp))
                            Text("알림 받기", style = ts(15.sp, W6))
                        }
                        Spacer(Modifier.weight(1f))
                        Box {
                            Row(
                                Modifier.alpha(if (alarm) 1f else 0.45f).clip(RoundedCornerShape(10.dp)).background(G.Surface2)
                                    .clickable(enabled = alarm) { beforeMenu = true }.height(38.dp).padding(horizontal = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(beforeText(before), style = ts(14.sp, W6))
                                Icon(Ico.Down, null, tint = G.InkSoft, modifier = Modifier.padding(start = 4.dp).size(13.dp))
                            }
                            DropdownMenu(expanded = beforeMenu, onDismissRequest = { beforeMenu = false }) {
                                BEFORES.forEach { b ->
                                    DropdownMenuItem(
                                        text = { Text(beforeText(b), style = ts(15.sp, if (b == before) W7 else W5, if (b == before) G.Accent else G.Ink)) },
                                        onClick = { before = b; beforeMenu = false },
                                    )
                                }
                            }
                        }
                    }
                }

                Foot(
                    canDelete = editId != null,
                    onDelete = { editId?.let { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.deleteEvent(it) }; close() },
                    onCancel = close,
                    onSave = ::save,
                )
            }
        }
    }

    // 끝나는 날 고르기(시작일 다음 날 ~ 1년)
    if (pickEnd) {
        val st = rememberDatePickerState(
            initialSelectedDateMillis = (end ?: base.plusDays(1)).utcMillis(),
            selectableDates = object : SelectableDates {
                override fun isSelectableDate(utcTimeMillis: Long): Boolean {
                    val d = utcDate(utcTimeMillis)
                    return d > base && d <= base.plusDays(365)
                }
            },
        )
        DatePickerDialog(
            onDismissRequest = { pickEnd = false },
            confirmButton = {
                TextButton(onClick = {
                    st.selectedDateMillis?.let { end = utcDate(it); repeat = "" }
                    pickEnd = false
                }) { Text("확인", style = ts(15.sp, W7, G.Accent)) }
            },
            dismissButton = { TextButton(onClick = { pickEnd = false }) { Text("취소", style = ts(15.sp, W6, G.InkSoft)) } },
        ) { DatePicker(state = st, showModeToggle = false) }
    }
}

// =====================================================================
// 음력 일정 창: 위는 목록(누르면 고치기), 아래는 입력(음력 월·일 + 반복 안 함/매년)
// =====================================================================

@Composable
fun LunarSheet(openId: String, onClose: () -> Unit) {
    val haptic = LocalHapticFeedback.current
    var editId by remember { mutableStateOf(openId.ifEmpty { null }) }
    val found = remember(editId, Store.lunar) { Store.lunar.firstOrNull { it.id == editId } }
    var title by remember(editId) { mutableStateOf(found?.title ?: "") }
    var color by remember(editId) { mutableStateOf(found?.color ?: "") }
    var lm by remember(editId) { mutableStateOf(found?.lm?.toString() ?: "") }
    var ld by remember(editId) { mutableStateOf(found?.ld?.toString() ?: "") }
    var yearly by remember(editId) { mutableStateOf(found?.yearly ?: true) }
    var titleErr by remember(editId) { mutableStateOf(false) }
    var dateErr by remember(editId) { mutableStateOf(false) }
    val focus = remember { FocusRequester() }
    val m = lm.toIntOrNull()?.takeIf { it in 1..12 }
    val d = ld.toIntOrNull()?.takeIf { it in 1..30 }
    val today = LocalDate.now()
    val next = remember(m, d) { if (m != null && d != null) Store.table?.next(m, d, today) else null }

    Sheet(onDismiss = onClose) { close ->
        fun save() {
            if (title.isBlank()) { titleErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            if (m == null || d == null) { dateErr = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return }
            val keepLy = found != null && !found.yearly && found.lm == m && found.ld == d
            val ly = when {
                yearly -> 0
                keepLy -> found!!.ly
                else -> next?.second ?: Store.table?.lunarOf(today)?.y ?: today.year
            }
            if (Store.upsertLunar(LunarEv(editId ?: newId(), title, color, m, d, yearly, ly))) {
                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); close()
            }
        }

        SheetHead("음력 일정", close)
        if (Store.lunar.isNotEmpty()) {
            Column(Modifier.padding(bottom = 10.dp)) {
                Store.lunar.forEach { e ->
                    ListRow(
                        e.color, e.title, "${e.lm}.${e.ld}" + if (e.yearly) " 매년" else "", editing = e.id == editId,
                        onClick = { editId = if (editId == e.id) null else e.id },
                        onDelete = { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.deleteLunar(e.id); if (e.id == editId) editId = null },
                    )
                }
            }
        }
        TitleField(title, { title = it; titleErr = false }, "음력 일정 제목 (예: 할머니 생신)", titleErr, focus, ::save)
        ColorRow(color) { color = it }
        Box(Modifier.fillMaxWidth().height(1.dp).background(G.LineSoft))
        Spacer(Modifier.height(12.dp))
        // 음력 날짜: 월 · 일 흰 칸 두 개
        Seg("음력 날짜", true) {
            NumBox(lm, { lm = it; dateErr = false }, "월", dateErr && m == null, Modifier.weight(1f))
            Spacer(Modifier.width(4.dp))
            NumBox(ld, { ld = it; dateErr = false }, "일", dateErr && d == null, Modifier.weight(1f))
        }
        Spacer(Modifier.height(8.dp))
        // 반복: 누를 때마다 매년 ↔ 반복 안 함
        Seg("반복", true) {
            Box(
                Modifier.weight(1f).height(36.dp).whiteBox().background(if (yearly) Color(0xFFF3F0FF) else Color.White)
                    .clickable { yearly = !yearly },
                contentAlignment = Alignment.Center,
            ) { Text(if (yearly) "매년" else "반복 안 함", style = ts(14.sp, W6, if (yearly) G.Accent else G.InkSoft)) }
        }
        if (next != null) {
            val (k, _) = next
            Text(
                "다음: ${k.year}년 ${k.monthValue}월 ${k.dayOfMonth}일 (${DAYS_KO[k.dow]}) 양력",
                style = ts(13.sp, W5, G.InkSoft), modifier = Modifier.padding(top = 10.dp, start = 4.dp),
            )
        }
        Foot(
            canDelete = editId != null,
            onDelete = { editId?.let { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.deleteLunar(it) }; close() },
            onCancel = close,
            onSave = ::save,
        )
    }
}

@Composable
private fun NumBox(value: String, onChange: (String) -> Unit, unit: String, error: Boolean, modifier: Modifier) {
    Row(modifier.height(36.dp).whiteBox(error), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
        BasicTextField(
            value = value,
            onValueChange = { onChange(it.filter(Char::isDigit).take(2)) },
            singleLine = true,
            textStyle = ts(15.sp, W6, tnum = true).copy(textAlign = TextAlign.End),
            cursorBrush = SolidColor(G.Accent),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Next),
            modifier = Modifier.width(26.dp),
        )
        Text(unit, style = ts(14.sp, W6, G.InkSoft), modifier = Modifier.padding(start = 2.dp))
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
        Row(Modifier.fillMaxWidth().padding(top = 18.dp), verticalAlignment = Alignment.CenterVertically) {
            Pill("로그아웃", danger = true, height = 42.dp) { scope.launch { Cloud.signOut(ctx); close() } }
            Spacer(Modifier.weight(1f))
            Pill("닫기", height = 42.dp, onClick = close)
        }
    }
}
