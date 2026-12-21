package com.gyeotduri.desk.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.togetherWith
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** 탭 바 높이(내비게이션 줄 제외). 화면 내용은 이만큼 아래를 비움. */
val TAB_H = 44.dp   // 아이콘만(글씨 없앤 만큼 낮춤)

@Composable
fun tabBarSpace(): Dp = TAB_H + WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()

@Composable
fun GyeotApp(startTab: Int = 0) {
    GyeotTheme {
        var tab by rememberSaveable { mutableIntStateOf(startTab) }
        // 캘린더 달(페이지)은 탭을 오가도 그대로
        val pager = rememberPagerState(initialPage = MONTH_PAGE0) { MONTH_PAGES }
        // 홈에서 누른 일정 → 캘린더에서 그 날 · 그 일정 열기
        var openReq by remember { mutableStateOf<OpenReq?>(null) }
        // 위젯에서 누르고 들어온 경우
        val ext = Nav.pending
        LaunchedEffect(ext) { if (ext != null) { openReq = ext; tab = 1; Nav.pending = null } }
        Box(Modifier.fillMaxSize().background(G.Bg)) {
            // 홈 ↔ 캘린더: 나가는 화면은 조금 밀리며 흐려지고, 들어오는 화면은 반대쪽에서 조금 들어오며 또렷해짐(0.25초)
            val shift = with(LocalDensity.current) { 16.dp.roundToPx() }
            AnimatedContent(
                targetState = tab,
                transitionSpec = {
                    val dir = if (targetState > initialState) 1 else -1   // 캘린더로 = 오른쪽에서, 홈으로 = 왼쪽에서
                    (slideInHorizontally(tween(250, delayMillis = 60, easing = FastOutSlowInEasing)) { dir * shift } +
                        fadeIn(tween(190, delayMillis = 60))) togetherWith
                        (slideOutHorizontally(tween(120)) { -dir * shift } + fadeOut(tween(110)))
                },
                label = "tab",
            ) { t ->
                when (t) {
                    0 -> HomeScreen(onOpen = { openReq = it; tab = 1 })
                    2 -> MemoScreen()
                    else -> CalendarScreen(pager, openReq, onOpened = { openReq = null })
                }
            }
            // 메모를 쓰는 동안엔 탭 바를 숨김(자판 위로 글 쓸 자리를 넓게)
            if (!(tab == 2 && MemoUi.open != null)) TabBar(tab, { tab = it }, Modifier.align(Alignment.BottomCenter))
            // 이전 버전 막기: 오래 확인 못 함 → 위쪽 알림 · 막힌 버전 → 화면 전체를 덮음
            val pol = com.gyeotduri.desk.update.Policy.state
            if (pol.mode == com.gyeotduri.desk.core.PMode.WARN) {
                PolicyBanner(pol, Modifier.align(Alignment.TopCenter).padding(top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding() + 6.dp))
            }
            if (pol.blocked) BlockScreen(pol)
        }
    }
}

/** 아래 탭(애플처럼 반투명 흰 바 + 가는 윗선): 홈 · 캘린더 · 메모장 */
@Composable
private fun TabBar(tab: Int, onTab: (Int) -> Unit, modifier: Modifier = Modifier) {
    val haptic = LocalHapticFeedback.current
    Column(
        modifier
            .fillMaxWidth()
            .background(Color.White.copy(alpha = 0.94f))
            .drawBehind { drawLine(Color(0x1F000000), Offset(0f, 0f), Offset(size.width, 0f), 1f) }
            .padding(WindowInsets.navigationBars.asPaddingValues()),
    ) {
        Row(Modifier.fillMaxWidth().height(TAB_H), horizontalArrangement = Arrangement.SpaceAround, verticalAlignment = Alignment.CenterVertically) {
            TabItem("홈", if (tab == 0) Ico.HomeOn else Ico.Home, tab == 0) { if (tab != 0) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onTab(0) }
            TabItem("캘린더", if (tab == 1) Ico.CalOn else Ico.Cal, tab == 1) { if (tab != 1) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onTab(1) }
            TabItem("메모장", if (tab == 2) Ico.MemoOn else Ico.Memo, tab == 2) { if (tab != 2) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove); onTab(2) }
        }
    }
}

@Composable
private fun TabItem(label: String, icon: ImageVector, on: Boolean, onClick: () -> Unit) {
    val color = if (on) G.Accent else Color(0xFFA1A1A8)
    Column(
        Modifier
            .width(100.dp)
            .clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick)
            .padding(vertical = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(icon, contentDescription = label, tint = color, modifier = Modifier.size(26.dp))
    }
}
