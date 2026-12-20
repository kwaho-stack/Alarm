package com.gyeotduri.desk.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.Memo
import com.gyeotduri.desk.core.NOTE_BODY
import com.gyeotduri.desk.core.NOTE_TITLE
import com.gyeotduri.desk.core.bulletContinue
import com.gyeotduri.desk.core.memoGroup
import com.gyeotduri.desk.core.memoLongWhen
import com.gyeotduri.desk.core.memoMatch
import com.gyeotduri.desk.core.memoName
import com.gyeotduri.desk.core.memoPreview
import com.gyeotduri.desk.core.memoShortWhen
import com.gyeotduri.desk.core.memoSorted
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.data.Store
import kotlinx.coroutines.delay

/*
 * 메모장 — 데스크톱 메모장과 같은 메모(로그인하면 계정으로 동기화).
 * 목록(고정됨 · 오늘 · 지난 7일 …, 회색 바탕 위 흰 묶음 카드) → 누르면 편집(제목 · 본문, 적으면 바로 저장).
 * 서버에는 몰아서 올림(Cloud.requestSoftSync) · 메모를 닫으면 바로 올림.
 */

/** 열어 둔 메모 id(새 메모는 아직 Store 에 없음). 편집 중엔 아래 탭 바를 숨김(App). */
object MemoUi {
    var open by mutableStateOf<String?>(null)
}

private val PanelBg = Color(0xFFF5F5F7)
private val Mark = Color(0x73FFC83D)

private fun newMemoId() = "m" + java.lang.Long.toString(System.currentTimeMillis(), 36) + java.lang.Long.toString((Math.random() * 1_679_616).toLong(), 36)

@Composable
fun MemoScreen() {
    val open = MemoUi.open
    if (open == null) MemoList(onOpen = { MemoUi.open = it }, onNew = { MemoUi.open = newMemoId() })
    else MemoEditor(open, onClose = { MemoUi.open = null })
}

// ---------------------------------------------------------------- 목록

private sealed interface Row0 {
    data class Head(val label: String) : Row0
    data class Item(val m: Memo, val first: Boolean, val last: Boolean) : Row0
}

@Composable
private fun MemoList(onOpen: (String) -> Unit, onNew: () -> Unit) {
    var q by remember { mutableStateOf("") }
    val now = remember(Store.memos) { System.currentTimeMillis() }
    val all = Store.memos
    val shown = memoSorted(all.filter { memoMatch(it, q) })
    val rows = remember(shown, now) {
        val out = ArrayList<Row0>()
        var last = ""
        shown.forEachIndexed { i, m ->
            val g = memoGroup(m, now)
            val first = g != last
            if (first) { out += Row0.Head(g); last = g }
            val next = shown.getOrNull(i + 1)
            out += Row0.Item(m, first, next == null || memoGroup(next, now) != g)
        }
        out
    }
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Box(Modifier.fillMaxSize().background(PanelBg)) {
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.fillMaxWidth().padding(top = top + 16.dp, start = 22.dp, end = 22.dp), verticalAlignment = Alignment.Bottom) {
                Text("메모장", style = ts(26.sp, W8, family = WantedSans, spacing = (-0.02).em))
                if (all.isNotEmpty()) Text("${all.size}개", style = ts(14.sp, W6, G.InkSoft), modifier = Modifier.padding(start = 8.dp, bottom = 4.dp))
            }
            if (all.isNotEmpty()) SearchBox(q, { q = it }, Modifier.padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 4.dp))
            if (all.isEmpty()) {
                EmptyMemo(onNew, Modifier.weight(1f))
            } else if (shown.isEmpty()) {
                Box(Modifier.fillMaxWidth().weight(1f).padding(top = 60.dp), contentAlignment = Alignment.TopCenter) {
                    Text("‘$q’\n검색 결과가 없어요", style = ts(14.sp, W5, G.InkSoft, lineHeight = 22.sp), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                }
            } else {
                LazyColumn(
                    Modifier.fillMaxWidth().weight(1f),
                    contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = tabBarSpace() + 96.dp),
                ) {
                    items(rows, key = { r -> if (r is Row0.Item) r.m.id else "h:" + (r as Row0.Head).label }) { r ->
                        when (r) {
                            is Row0.Head -> Text(
                                r.label, style = ts(12.5.sp, W7, G.InkFaint),
                                modifier = Modifier.padding(start = 6.dp, top = 18.dp, bottom = 7.dp),
                            )
                            is Row0.Item -> MemoRow(r, q, now) { onOpen(r.m.id) }
                        }
                    }
                }
            }
        }
        if (all.isNotEmpty()) NewButton(onNew, Modifier.align(Alignment.BottomEnd).padding(end = 20.dp, bottom = tabBarSpace() + 20.dp))
    }
}

@Composable
private fun SearchBox(q: String, onQ: (String) -> Unit, modifier: Modifier = Modifier) {
    BasicTextField(
        value = q, onValueChange = { onQ(it.replace("\n", "").take(40)) },
        singleLine = true, textStyle = ts(15.sp, W5), cursorBrush = SolidColor(G.Accent),
        modifier = modifier.fillMaxWidth(),
        decorationBox = { inner ->
            Row(
                Modifier.fillMaxWidth().height(42.dp).clip(RoundedCornerShape(12.dp)).background(Color(0x14767680)).padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Ico.Search, contentDescription = null, tint = G.InkSoft, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Box(Modifier.weight(1f)) {
                    if (q.isEmpty()) Text("메모 검색", style = ts(15.sp, W5, G.InkFaint))
                    inner()
                }
                if (q.isNotEmpty()) Icon(Ico.Close, contentDescription = "지우기", tint = G.InkSoft, modifier = Modifier.size(18.dp).clickable { onQ("") })
            }
        },
    )
}

/** 찾은 글자에 노란 표시. */
private fun highlight(text: String, q: String): androidx.compose.ui.text.AnnotatedString {
    val b = androidx.compose.ui.text.AnnotatedString.Builder(text)
    val k = q.trim()
    if (k.isNotEmpty()) {
        var i = text.indexOf(k, ignoreCase = true)
        while (i >= 0) {
            b.addStyle(androidx.compose.ui.text.SpanStyle(background = Mark), i, i + k.length)
            i = text.indexOf(k, i + k.length, ignoreCase = true)
        }
    }
    return b.toAnnotatedString()
}

@Composable
private fun MemoRow(r: Row0.Item, q: String, now: Long, onClick: () -> Unit) {
    val m = r.m
    val shape = RoundedCornerShape(
        topStart = if (r.first) 16.dp else 0.dp, topEnd = if (r.first) 16.dp else 0.dp,
        bottomStart = if (r.last) 16.dp else 0.dp, bottomEnd = if (r.last) 16.dp else 0.dp,
    )
    Box(
        Modifier.fillMaxWidth().clip(shape).background(Color.White).clickable(onClick = onClick)
            .drawBehind { if (!r.last) drawLine(G.LineSoft, Offset(16.dp.toPx(), size.height - 0.5f), Offset(size.width, size.height - 0.5f), 1f) }
            .padding(horizontal = 16.dp, vertical = 12.dp),
    ) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (m.pin > 0) Icon(Ico.Pin, contentDescription = "고정됨", tint = G.Accent, modifier = Modifier.size(14.dp).padding(end = 1.dp))
                if (m.pin > 0) Spacer(Modifier.width(4.dp))
                Text(highlight(memoName(m), q), style = ts(16.sp, W7, spacing = (-0.01).em), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Spacer(Modifier.height(3.dp))
            Row {
                Text(memoShortWhen(m.at, now), style = ts(13.5.sp, W6, G.Ink.copy(alpha = 0.55f), tnum = true))
                Spacer(Modifier.width(8.dp))
                Text(highlight(memoPreview(m), q), style = ts(13.5.sp, W5, G.InkSoft), maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
private fun NewButton(onClick: () -> Unit, modifier: Modifier = Modifier) {
    val haptic = LocalHapticFeedback.current
    Box(
        modifier.size(58.dp).press { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onClick() }
            .softShadow(CircleShape, 8.dp).clip(CircleShape).background(G.Accent),
        contentAlignment = Alignment.Center,
    ) { Icon(Ico.Plus, contentDescription = "새 메모", tint = Color.White, modifier = Modifier.size(26.dp)) }
}

@Composable
private fun EmptyMemo(onNew: () -> Unit, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxWidth().padding(bottom = tabBarSpace() + 40.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
        Box(
            Modifier.size(84.dp).softShadow(RoundedCornerShape(26.dp), 8.dp).clip(RoundedCornerShape(26.dp)).background(Color.White),
            contentAlignment = Alignment.Center,
        ) { Icon(Ico.Memo, contentDescription = null, tint = G.Accent, modifier = Modifier.size(44.dp)) }
        Spacer(Modifier.height(18.dp))
        Text("아직 메모가 없어요", style = ts(17.sp, W8))
        Spacer(Modifier.height(8.dp))
        Text(
            "회의 내용, 자주 쓰는 문구, 전화번호를 적어 두세요\n로그인하면 PC에서도 그대로 보여요",
            style = ts(14.sp, W5, G.InkSoft, lineHeight = 22.sp), textAlign = androidx.compose.ui.text.style.TextAlign.Center,
        )
        Spacer(Modifier.height(20.dp))
        Pill("＋ 첫 메모 쓰기", primary = true, height = 42.dp, onClick = onNew)
    }
}

// ---------------------------------------------------------------- 편집

@Composable
private fun MemoEditor(id: String, onClose: () -> Unit) {
    val orig = remember(id) { Store.memos.firstOrNull { it.id == id } }
    var title by remember(id) { mutableStateOf(orig?.title ?: "") }
    var body by remember(id) { mutableStateOf(TextFieldValue(orig?.body ?: "")) }
    var pin by remember(id) { mutableLongStateOf(orig?.pin ?: 0L) }
    var at by remember(id) { mutableLongStateOf(orig?.at ?: System.currentTimeMillis()) }
    var dirty by remember(id) { mutableStateOf(false) }      // 아직 휴대폰에 저장 안 한 것 있음 → 회색 점
    var armed by remember(id) { mutableStateOf(false) }      // 삭제: 한 번 더 누르면
    val haptic = LocalHapticFeedback.current

    fun save() {
        if (!dirty) return
        Store.putMemo(Memo(id, title, body.text, pin, at))   // 다 비었으면 지움
        dirty = false
    }
    fun edit() { at = System.currentTimeMillis(); dirty = true; armed = false }
    val saveNow by rememberUpdatedState { save() }
    // 쓰다가 0.4초 멈추면 휴대폰에 저장(서버엔 Cloud 가 몰아서)
    LaunchedEffect(title, body.text, pin) { if (dirty) { delay(400); save() } }
    LaunchedEffect(armed) { if (armed) { delay(3000); armed = false } }
    // 닫거나 다른 탭으로 가면: 저장 + 서버에 바로 올림
    DisposableEffect(id) { onDispose { saveNow(); Cloud.requestSync() } }
    BackHandler { onClose() }

    val titleFocus = remember { FocusRequester() }
    val bodyFocus = remember { FocusRequester() }
    LaunchedEffect(id) { if (orig == null) { delay(150); runCatching { titleFocus.requestFocus() } } }

    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    val bottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    Column(Modifier.fillMaxSize().background(Color.White).imePadding().padding(top = top, bottom = bottom)) {
        // 위: 뒤로 · 저장 점 · 고정 · 삭제
        Row(Modifier.fillMaxWidth().height(52.dp).padding(start = 6.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(
                Modifier.clip(RoundedCornerShape(10.dp)).clickable { onClose() }.padding(horizontal = 6.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Ico.Prev, contentDescription = "뒤로", tint = G.Accent, modifier = Modifier.size(24.dp))
                Text("메모장", style = ts(16.sp, W6, G.Accent))
            }
            Spacer(Modifier.weight(1f))
            SavedDot(dirty)
            Spacer(Modifier.width(6.dp))
            IconBtn(Ico.Pin, if (pin > 0) "고정 풀기" else "맨 위에 고정", if (pin > 0) G.Accent else G.InkSoft) {
                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                pin = if (pin > 0) 0L else System.currentTimeMillis(); dirty = true
            }
            val delBg by animateColorAsState(if (armed) G.Red else Color.Transparent, tween(150), label = "del")
            Row(
                Modifier.height(36.dp).clip(RoundedCornerShape(10.dp)).background(delBg)
                    .clickable {
                        val empty = title.isBlank() && body.text.isBlank()
                        if (!armed && !empty) { armed = true; haptic.performHapticFeedback(HapticFeedbackType.LongPress); return@clickable }
                        Store.deleteMemo(id); dirty = false; title = ""; body = TextFieldValue("")
                        onClose()
                    }
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Ico.Trash, contentDescription = "삭제", tint = if (armed) Color.White else G.InkSoft, modifier = Modifier.size(21.dp))
                if (armed) Text(" 한 번 더 눌러 삭제", style = ts(13.sp, W7, Color.White))
            }
        }
        Column(Modifier.fillMaxWidth().weight(1f).padding(horizontal = 22.dp)) {
            val n = body.text.length
            Text(
                memoLongWhen(at, System.currentTimeMillis()) + if (n > 0) " · ${"%,d".format(n)}자" else "",
                style = ts(13.sp, W6, G.InkSoft, tnum = true), modifier = Modifier.padding(top = 2.dp),
            )
            BasicTextField(
                value = title,
                onValueChange = { v -> val t = v.replace("\n", " ").take(NOTE_TITLE); if (t != title) { title = t; edit() } },
                singleLine = true,
                textStyle = ts(25.sp, W8, family = WantedSans, spacing = (-0.02).em),
                cursorBrush = SolidColor(G.Accent),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                keyboardActions = KeyboardActions(onNext = { runCatching { bodyFocus.requestFocus() } }),
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 8.dp).focusRequester(titleFocus),
                decorationBox = { inner ->
                    Box { if (title.isEmpty()) Text("제목", style = ts(25.sp, W8, G.InkFaint, family = WantedSans, spacing = (-0.02).em)); inner() }
                },
            )
            BasicTextField(
                value = body,
                onValueChange = { nv ->
                    val old = body.text
                    val r = bulletContinue(old, nv.text, nv.selection.start)
                    val v = if (r != null) TextFieldValue(r.first, TextRange(r.second)) else nv
                    body = if (v.text.length > NOTE_BODY) v.copy(text = v.text.take(NOTE_BODY)) else v
                    if (body.text != old) edit()
                },
                textStyle = ts(16.sp, W5, lineHeight = 27.sp),
                cursorBrush = SolidColor(G.Accent),
                modifier = Modifier.fillMaxWidth().weight(1f).padding(bottom = 12.dp).focusRequester(bodyFocus),
                decorationBox = { inner ->
                    Box(Modifier.fillMaxSize()) {
                        if (body.text.isEmpty()) Text("여기에 적으면 바로 저장돼요\n- 로 시작하면 줄을 바꿔도 글머리가 이어져요", style = ts(16.sp, W5, G.InkFaint, lineHeight = 27.sp))
                        inner()
                    }
                },
            )
        }
    }
}

/** 저장 표시: 글씨 없이 점만 — 회색(깜빡) = 저장 중 · 초록 = 저장됨. */
@Composable
private fun SavedDot(saving: Boolean) {
    val blink = rememberInfiniteTransition(label = "dot")
    val a by blink.animateFloat(1f, 0.25f, infiniteRepeatable(tween(450), RepeatMode.Reverse), label = "a")
    val c by animateColorAsState(if (saving) G.InkFaint else Color(0xFF34C38F), tween(200), label = "c")
    Box(Modifier.size(8.dp).alpha(if (saving) a else 1f).clip(CircleShape).background(c))
}

@Composable
private fun IconBtn(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, tint: Color, onClick: () -> Unit) {
    Box(Modifier.size(40.dp).clip(RoundedCornerShape(10.dp)).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, contentDescription = label, tint = tint, modifier = Modifier.size(21.dp))
    }
}
