package com.gyeotduri.desk.ui

import android.app.Activity
import android.widget.Toast
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.Occ
import com.gyeotduri.desk.core.dow
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.data.Store
import com.gyeotduri.desk.update.Updater
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.LocalDate

/** 홈에서 일정을 누르면 캘린더에서 그 날 · 그 일정을 엶. */
data class OpenReq(
    val date: LocalDate, val id: String?, val lunar: Boolean,
    val add: Boolean = false,          // 새 일정 입력으로 바로(위젯 +)
    val monthOnly: Boolean = false,    // 그 달만 보여 주기(위젯 달 이름)
)

/** 앱 밖(위젯)에서 들어온 열기 요청 → 캘린더 탭으로. */
object Nav {
    var pending by mutableStateOf<OpenReq?>(null)
}

/** 홈: 제목 · 로그인 · 오늘 일정 · 내일 일정 · 앱 업데이트 */
@Composable
fun HomeScreen(onOpen: (OpenReq) -> Unit) {
    // 날짜가 바뀌면(자정) 오늘·내일도 바뀌게 1분마다 확인
    var today by remember { mutableStateOf(LocalDate.now()) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(60_000L - (System.currentTimeMillis() % 60_000L))
            today = LocalDate.now()
        }
    }
    val ctx = LocalContext.current
    // 켤 때 한 번 새 버전 확인(윈도우 프로그램처럼)
    LaunchedEffect(Unit) { Updater.checkOnce(ctx) }
    val scope = rememberCoroutineScope()
    var accountOpen by remember { mutableStateOf(false) }
    // 구글 로그인(안드로이드 계정 고르기 창)
    val login: () -> Unit = {
        val act = ctx as? Activity
        if (act != null) scope.launch {
            Cloud.signIn(act)?.let { Toast.makeText(ctx, it, Toast.LENGTH_LONG).show() }
        }
    }
    val signedIn = Cloud.account != null
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(top = top + 12.dp, start = 20.dp, end = 20.dp, bottom = tabBarSpace() + 20.dp),
    ) {
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(
                "곁두리\n데스크", style = ts(TITLE_SIZE, W8, family = WantedSans, spacing = (-0.02).em, lineHeight = TITLE_LINE),
                modifier = Modifier.weight(1f).padding(start = 2.dp),
            )
            ProfileButton(signedIn, onClick = { if (signedIn) accountOpen = true else login() })
        }
        Spacer(Modifier.height(22.dp))
        // 로그인 뒤에도 같은 모양 그대로(문구만 바뀜)
        LoginCard(signedIn, today, onClick = login)
        Spacer(Modifier.height(14.dp))
        DayBox("오늘 일정", today, "오늘은 일정이 없어요", onOpen)
        Spacer(Modifier.height(14.dp))
        DayBox("내일 일정", today.plusDays(1), "내일은 일정이 없어요", onOpen)
        Spacer(Modifier.height(14.dp))
        UpdateBox()
    }
    if (accountOpen) AccountSheet(onClose = { accountOpen = false })
}

/** 홈 제목 글자 크기 · 한 줄 높이 · 프로필 동그라미 지름. */
private val TITLE_SIZE = 22.sp
private val TITLE_LINE = 26.sp
private val AVATAR = 36.dp

/** 오른쪽 동그란 프로필(로그인 전에는 빈 사람 모양) — 위치는 두 줄 제목의 세로 가운데. */
@Composable
private fun ProfileButton(signedIn: Boolean, onClick: () -> Unit) {
    if (signedIn) {
        Box(Modifier.press(onClick = onClick).softShadow(CircleShape, 3.dp)) { ProfilePhoto(AVATAR) }
    } else Box(
        Modifier.size(AVATAR).press(onClick = onClick).clip(CircleShape).background(G.Surface2),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.size(19.dp)) {
            val c = Color(0xFFB4B4BC)
            drawCircle(c, radius = size.width * 0.22f, center = Offset(size.width / 2, size.height * 0.32f))
            drawArc(c, 180f, 180f, true, topLeft = Offset(size.width * 0.12f, size.height * 0.62f), size = Size(size.width * 0.76f, size.height * 0.7f))
        }
    }
}

@Composable
private fun LoginCard(signedIn: Boolean, today: LocalDate, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(G.AccentSoft)
            .padding(start = 18.dp, end = 14.dp, top = 14.dp, bottom = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(if (signedIn) "모바일로 간편하게 사용해보세요" else "로그인하고 일정 맞추기", style = ts(15.sp, W7))
            Spacer(Modifier.height(3.dp))
            Text(
                if (signedIn) "${today.year}년 ${today.monthValue}월 ${today.dayOfMonth}일 (${DAYS_KO[today.dow]})"
                else "PC 프로그램과 일정이 자동으로 같아져요",
                style = ts(13.sp, W5, G.InkSoft),
            )
        }
        if (!signedIn) {
            Spacer(Modifier.width(10.dp))
            // 누른 뒤에도 글씨는 그대로 '로그인'(두 번 눌러도 Cloud.signIn 이 한 번만 진행)
            Pill("로그인", primary = true, height = 36.dp, onClick = onClick)
        }
    }
}

/** 그날 일정 상자: 캘린더에서 날짜를 눌렀을 때와 같은 목록(색 동그라미 · 제목 · 시간). 누르면 캘린더로. */
@Composable
private fun DayBox(title: String, day: LocalDate, empty: String, onOpen: (OpenReq) -> Unit) {
    val list = remember(Store.events, Store.lunar, day) { Store.cal.occ(day) }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(start = 10.dp, end = 10.dp, top = 16.dp, bottom = 8.dp)) {
            Row(Modifier.fillMaxWidth().padding(start = 10.dp, end = 10.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(title, style = ts(16.sp, W7, spacing = (-0.02).em), modifier = Modifier.weight(1f))
                Text("${day.monthValue}월 ${day.dayOfMonth}일 (${DAYS_KO[day.dow]})", style = ts(14.sp, W7, G.Accent))
            }
            if (list.isEmpty()) {
                Text(empty, style = ts(14.sp, W5, G.InkFaint), modifier = Modifier.padding(horizontal = 10.dp, vertical = 12.dp))
            } else {
                list.forEach { o -> DayRow(o) { onOpen(OpenReq(day, o.id, o.isLunar)) } }
            }
        }
    }
}

@Composable
private fun DayRow(o: Occ, onClick: () -> Unit) {
    val haptic = LocalHapticFeedback.current
    val src = remember { MutableInteractionSource() }
    val pressed by src.collectIsPressedAsState()
    Row(
        Modifier.fillMaxWidth().height(44.dp).clip(RoundedCornerShape(10.dp))
            .background(if (pressed) G.Surface2 else Color.Transparent)
            .clickable(src, indication = null) { haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onClick() }
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        ColorDot(o.color)
        Spacer(Modifier.width(10.dp))
        Text(o.title, style = ts(15.sp, W6), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        val et = o.ev?.etime ?: ""
        val right = if (o.isLunar) "음력" else if (o.time.isNotEmpty() && et.isNotEmpty()) "${o.time}~$et" else o.time
        if (right.isNotEmpty()) Text(right, style = ts(13.sp, W6, G.InkSoft, tnum = true), modifier = Modifier.padding(start = 6.dp))
    }
}

/** 앱 버전 · 새 버전 받기(윈도우 프로그램 설정의 업데이트와 같은 흐름). */
@Composable
private fun UpdateBox() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val st = Updater.state
    val ver = remember { Updater.installedName(ctx) }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(start = 20.dp, end = 14.dp, top = 14.dp, bottom = 14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("앱 버전 $ver", style = ts(15.sp, W7, tnum = true))
                    Spacer(Modifier.height(2.dp))
                    val (msg, accent) = when (st) {
                        is Updater.St.Idle -> "새 버전 확인 전이에요" to false
                        is Updater.St.Checking -> "새 버전 확인 중…" to false
                        is Updater.St.Latest -> "최신 버전이에요" to false
                        is Updater.St.Available -> "새 버전이 있어요 · ${st.ver}" to true
                        is Updater.St.Down -> "받는 중 · ${st.pct}%" to true
                        is Updater.St.Failed -> st.msg to false
                    }
                    Text(msg, style = ts(13.sp, if (accent) W6 else W5, if (accent) G.Accent else G.InkSoft, tnum = true), maxLines = 2)
                }
                Spacer(Modifier.width(10.dp))
                when (st) {
                    is Updater.St.Available -> Pill("업데이트", primary = true, height = 36.dp) { scope.launch { Updater.update(ctx) } }
                    is Updater.St.Down -> Pill("받는 중", height = 36.dp, enabled = false) {}
                    is Updater.St.Checking -> Pill("확인 중", height = 36.dp, enabled = false) {}
                    else -> Pill("업데이트 확인", height = 36.dp) { scope.launch { Updater.check(ctx) } }
                }
            }
            if (st is Updater.St.Down) {
                Spacer(Modifier.height(10.dp))
                Box(Modifier.fillMaxWidth().height(5.dp).clip(CircleShape).background(G.Surface2)) {
                    Box(Modifier.fillMaxWidth(st.pct / 100f).height(5.dp).clip(CircleShape).background(G.Accent))
                }
            }
        }
    }
}
