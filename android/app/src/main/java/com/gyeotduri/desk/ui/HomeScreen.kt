package com.gyeotduri.desk.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.gyeotduri.desk.R
import com.gyeotduri.desk.alarm.Alarms
import com.gyeotduri.desk.core.DAYS_KO
import com.gyeotduri.desk.core.Occ
import com.gyeotduri.desk.core.beforeText
import com.gyeotduri.desk.core.dow
import com.gyeotduri.desk.core.nextSlot
import com.gyeotduri.desk.core.otCapacity
import com.gyeotduri.desk.core.ruleText
import com.gyeotduri.desk.core.slotText
import com.gyeotduri.desk.data.Store
import kotlinx.coroutines.delay
import java.time.LocalDate
import java.time.LocalDateTime

/** 홈: 인사 · 오늘 일정 · 초과근무 가능 시간 · 매 시 기록 알림 (데스크톱 첫 화면과 같은 구성) */
@Composable
fun HomeScreen(onOpenCalendar: () -> Unit) {
    // 1분마다 시각을 새로(다음 알림·날짜가 바뀌게)
    var now by remember { mutableStateOf(LocalDateTime.now()) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(60_000L - (System.currentTimeMillis() % 60_000L))
            now = LocalDateTime.now()
        }
    }
    val today = now.toLocalDate()
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(top = top + 10.dp, start = 20.dp, end = 20.dp, bottom = tabBarSpace() + 20.dp),
    ) {
        Text("곁두리 데스크", style = ts(17.sp, W8, family = WantedSans, spacing = (-0.01).em), modifier = Modifier.padding(start = 2.dp, top = 6.dp, bottom = 14.dp))
        Hero(today)
        Spacer(Modifier.height(14.dp))
        TodayCard(today, onOpenCalendar)
        Spacer(Modifier.height(14.dp))
        OtCard(today)
        Spacer(Modifier.height(14.dp))
        AlarmCard(now)
    }
}

@Composable
private fun Hero(today: LocalDate) {
    val info = Store.info(today)
    val haptic = LocalHapticFeedback.current
    val ctx = LocalContext.current
    val shape = RoundedCornerShape(20.dp)
    val date = "${today.year}년 ${today.monthValue}월 ${today.dayOfMonth}일 ${DAYS_KO[today.dow]}요일" +
        (if (info.holiday && info.reason != null && !info.reason.endsWith("요일")) " · " + info.reason else "")
    Box(
        Modifier
            .fillMaxWidth()
            .softShadow(shape)
            .clip(shape)
            .background(
                Brush.linearGradient(
                    0f to Color(0xFFEFE9FF), 0.55f to Color(0xFFF5F1FF), 1f to Color.White,
                    start = Offset.Zero, end = Offset(900f, 420f),
                )
            ),
    ) {
        Image(
            painterResource(R.drawable.hero_doc), contentDescription = null,
            modifier = Modifier.align(Alignment.BottomEnd).offset(x = (-6).dp, y = 24.dp).width(150.dp).alpha(0.5f),
        )
        Column(Modifier.padding(22.dp)) {
            Text("안녕하세요 👋", style = ts(28.sp, W8, family = WantedSans, spacing = (-0.02).em))
            Spacer(Modifier.height(6.dp))
            Text(date, style = ts(14.sp, W5, G.InkSoft))
            Spacer(Modifier.height(16.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    buildAnnotatedString {
                        append("오늘은 ")
                        withStyle(SpanStyle(color = G.Accent, fontWeight = W8)) { append(if (info.holiday) "휴일" else "평일") }
                        append("입니다")
                    },
                    style = ts(18.sp, W7, spacing = (-0.02).em),
                )
                Spacer(Modifier.width(6.dp))
                // 오늘만 평일 ↔ 휴일 바꾸기(매 시 알림 시각도 따라 바뀜)
                Box(
                    Modifier.size(28.dp).clip(RoundedCornerShape(8.dp)).background(G.AccentTint)
                        .press { haptic.performHapticFeedback(HapticFeedbackType.LongPress); Store.swapToday(); Alarms.schedule(ctx) },
                    contentAlignment = Alignment.Center,
                ) { Icon(Ico.Swap, if (info.holiday) "평일로 바꾸기" else "휴일로 바꾸기", tint = G.Accent, modifier = Modifier.size(17.dp)) }
            }
        }
    }
}

@Composable
private fun TodayCard(today: LocalDate, onOpenCalendar: () -> Unit) {
    val cal = Store.cal
    val list = remember(Store.events, Store.lunar, today) { cal.occ(today) }
    val tmr = remember(Store.events, Store.lunar, today) {
        // 내일 일정(오늘부터 이어지는 기간 일정은 빼고)
        cal.occ(today.plusDays(1)).filter { it.start > today }
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(bottom = 10.dp)) {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 14.dp, top = 18.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("오늘 일정", style = ts(16.sp, W7, spacing = (-0.02).em), modifier = Modifier.weight(1f))
                Row(Modifier.press(onClick = onOpenCalendar).padding(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("캘린더", style = ts(13.sp, W6, G.InkSoft))
                    Icon(Ico.Chevron, null, tint = G.InkSoft, modifier = Modifier.size(14.dp))
                }
            }
            if (list.isEmpty()) {
                Text("오늘은 일정이 없어요", style = ts(14.sp, W5, G.InkFaint), modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp))
            } else {
                list.forEachIndexed { i, o -> EvRow(o, divider = i > 0) }
            }
            if (tmr.isNotEmpty()) {
                Text("내일", style = ts(12.sp, W7, G.InkFaint), modifier = Modifier.padding(start = 20.dp, top = 8.dp, bottom = 2.dp))
                Column(Modifier.alpha(0.55f)) { tmr.forEachIndexed { i, o -> EvRow(o, divider = i > 0) } }
            }
        }
    }
}

/** 목록 한 줄: 색 막대 · 제목 · 반복/알림 · 시간 */
@Composable
fun EvRow(o: Occ, divider: Boolean) {
    val c = evColor(o.color)
    val sub = buildList {
        if (o.ev != null && o.base != null) ruleText(o.base, o.ev, o.start).takeIf { it.isNotEmpty() }?.let(::add)
        if (o.isLunar) add("음력 ${o.lun!!.lm}월 ${o.lun.ld}일")
        o.ev?.let { if (it.alarm) add("🔔 " + beforeText(it.before)) }
    }.joinToString(" · ")
    Column(Modifier.padding(horizontal = 12.dp)) {
        if (divider) Box(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(1.dp).background(G.LineSoft))
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(4.dp, 34.dp).clip(RoundedCornerShape(2.dp)).background(c.cf))
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(o.title, style = ts(15.sp, W6), maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (sub.isNotEmpty()) Text(sub, style = ts(12.5.sp, W5, G.InkSoft), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 2.dp))
            }
            Spacer(Modifier.width(8.dp))
            if (o.time.isNotEmpty()) Text(o.time, style = ts(14.sp, W7, tnum = true))
            else Text("하루 종일", style = ts(13.sp, W6, G.InkSoft))
        }
    }
}

@Composable
private fun OtCard(today: LocalDate) {
    val ot = remember(today) { otCapacity(today) }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(horizontal = 20.dp, vertical = 18.dp)) {
            Text("${ot.month}월 초과근무 가능 시간", style = ts(16.sp, W7, spacing = (-0.02).em))
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.Bottom) {
                Text("${ot.hours}", style = ts(40.sp, W8, family = WantedSans, spacing = (-0.03).em, tnum = true))
                Text("시간", style = ts(17.sp, W7, G.InkSoft), modifier = Modifier.padding(start = 4.dp, bottom = 6.dp))
            }
            Spacer(Modifier.height(6.dp))
            Text(
                "오늘부터 ${ot.month}월 ${ot.lastDay}일까지 ${ot.usable}일 × 4시간" + (if (ot.excluded > 0) " (둘째·넷째 금요일 ${ot.excluded}일 제외)" else ""),
                style = ts(12.5.sp, W5, G.InkSoft),
            )
        }
    }
}

@Composable
private fun AlarmCard(now: LocalDateTime) {
    val ctx = LocalContext.current
    val haptic = LocalHapticFeedback.current
    val on = Store.enabled
    val next = remember(now, Store.minute, Store.enabled, Store.override) {
        if (on) nextSlot(Store.minute, now) { Store.info(it) } else null
    }
    val askNoti = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { Alarms.schedule(ctx) }
    fun setOn(v: Boolean) {
        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        Store.changeEnabled(v)
        Alarms.schedule(ctx)
        if (v && Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) askNoti.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
    fun step(d: Int) {
        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        Store.changeMinute(Store.minute + d)
        Alarms.schedule(ctx)
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(start = 20.dp, end = 20.dp, top = 18.dp, bottom = 4.dp)) {
            Row(Modifier.padding(bottom = 14.dp), verticalAlignment = Alignment.Top) {
                Column(Modifier.weight(1f).alpha(if (on) 1f else 0.4f)) {
                    Text("매 시 초과근무 기록 알림", style = ts(16.sp, W7, spacing = (-0.02).em))
                    Text(
                        if (!on) "알림이 꺼져 있어요" else if (next != null) "다음 알림 · " + slotText(next, now) else "",
                        style = ts(13.sp, W6, if (on) G.Accent else G.InkSoft), modifier = Modifier.padding(top = 4.dp),
                    )
                }
                Switch(on, ::setOn, Modifier.padding(top = 1.dp))
            }
            Box(Modifier.fillMaxWidth().height(1.dp).background(G.LineSoft))
            Row(Modifier.fillMaxWidth().padding(top = 10.dp, bottom = 12.dp).alpha(if (on) 1f else 0.4f), verticalAlignment = Alignment.CenterVertically) {
                Text("알림 시간", style = ts(15.sp, W6), modifier = Modifier.weight(1f))
                Row(Modifier.clip(RoundedCornerShape(10.dp)).background(G.Surface2).padding(2.dp), verticalAlignment = Alignment.CenterVertically) {
                    StepBtn("−") { step(-1) }
                    Text(
                        buildAnnotatedString {
                            append("매 시 ")
                            withStyle(SpanStyle(color = G.Accent, fontWeight = W7, fontSize = 16.sp)) { append("%02d".format(Store.minute)) }
                            append("분")
                        },
                        style = ts(14.sp, W6, G.InkSoft, tnum = true), modifier = Modifier.padding(horizontal = 4.dp),
                    )
                    StepBtn("+") { step(1) }
                }
            }
        }
    }
}

@Composable
private fun StepBtn(t: String, onClick: () -> Unit) {
    Box(Modifier.size(34.dp, 30.dp).clip(RoundedCornerShape(8.dp)).press(onClick = onClick), contentAlignment = Alignment.Center) {
        Text(t, style = ts(18.sp, W5, G.InkSoft))
    }
}
