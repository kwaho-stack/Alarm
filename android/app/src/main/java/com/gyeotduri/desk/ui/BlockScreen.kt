package com.gyeotduri.desk.ui

import android.app.Activity
import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.core.PMode
import com.gyeotduri.desk.core.PolicyState
import com.gyeotduri.desk.update.Policy
import com.gyeotduri.desk.update.Updater
import kotlinx.coroutines.launch

/*
 * 이전 버전 막기 화면 — 데스크톱과 같은 문구.
 * 업데이트 필요: 업데이트 버튼 · 영구 금지: 끝내기만 · 오래 확인 못 함: 다시 확인.
 */

private val Soft = Color(0xFFF0EBFF)
private val BanSoft = Color(0xFFFFEEF0)
private val BanInk = Color(0xFFE5484D)

@Composable
fun BlockScreen(st: PolicyState) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var err by remember { mutableStateOf("") }
    BackHandler { (ctx as? Activity)?.finishAffinity() }
    val up = Updater.state
    val downloading = up is Updater.St.Down
    val top = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    val bottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    Column(
        Modifier.fillMaxSize()
            .background(Brush.linearGradient(listOf(Color(0xFFF5F1FF), Color.White), end = androidx.compose.ui.geometry.Offset(0f, 1400f)))
            .clickable(remember { MutableInteractionSource() }, indication = null) {}   // 뒤 화면 못 누르게
            .padding(top = top + 64.dp, bottom = bottom + 28.dp, start = 24.dp, end = 24.dp),
    ) {
        val ban = st.mode == PMode.BAN
        Box(Modifier.size(56.dp).clip(RoundedCornerShape(18.dp)).background(if (ban) BanSoft else Soft), contentAlignment = Alignment.Center) {
            Icon(
                when (st.mode) { PMode.BAN -> Ico.Ban; PMode.STALE -> Ico.Retry; else -> Ico.Download },
                contentDescription = null, tint = if (ban) BanInk else G.Accent, modifier = Modifier.size(30.dp),
            )
        }
        Spacer(Modifier.height(22.dp))
        val title = when {
            downloading -> "새 버전을\n받고 있어요"
            ban -> "사용할 수 없는\n버전입니다"
            st.mode == PMode.STALE -> "버전 확인이\n필요해요"
            else -> "새 버전으로\n업데이트해 주세요"
        }
        Text(title, style = ts(24.sp, W8, family = WantedSans, spacing = (-0.02).em, lineHeight = 32.sp))
        Spacer(Modifier.height(10.dp))
        val hint = when {
            downloading -> "잠시만 기다려 주세요. 다 받으면 설치 창이 떠요."
            ban -> "이 버전은 더 이상 쓸 수 없어요. 앱을 받은 곳에 문의해 주세요."
            st.mode == PMode.STALE -> "일주일 넘게 버전을 확인하지 못했어요. 인터넷에 연결한 뒤 다시 확인해 주세요. 일정과 메모는 그대로 있어요."
            else -> "지금 버전은 더 이상 쓸 수 없어요. 업데이트해도 일정과 메모는 그대로예요."
        }
        Text(hint, style = ts(14.sp, W5, G.InkSoft, lineHeight = 22.sp))
        if (st.msg.isNotEmpty() && !downloading) {
            Spacer(Modifier.height(16.dp))
            Row(Modifier.height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
                Box(Modifier.width(3.dp).fillMaxHeight().clip(CircleShape).background(G.Accent))
                Spacer(Modifier.width(10.dp))
                Text(st.msg, style = ts(14.sp, W5, G.Ink, lineHeight = 21.sp))
            }
        }
        if (st.mode == PMode.UPDATE && st.need.isNotEmpty() && !downloading) {
            Spacer(Modifier.height(16.dp))
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Color(0x14767680)).padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text("지금 ${st.current}", style = ts(14.sp, W6, G.InkSoft, tnum = true))
                Text("→", style = ts(14.sp, W6, G.InkFaint))
                Text("${st.need} 이상", style = ts(14.sp, W7, G.Accent, tnum = true))
            }
        }
        if (downloading) {
            val pct = (up as Updater.St.Down).pct
            Spacer(Modifier.height(20.dp))
            Box(Modifier.fillMaxWidth().height(8.dp).clip(CircleShape).background(Color(0x14767680))) {
                Box(Modifier.fillMaxWidth(pct.coerceIn(0, 100) / 100f).height(8.dp).clip(CircleShape).background(G.Accent))
            }
            Spacer(Modifier.height(8.dp))
            Text("$pct%", style = ts(13.sp, W6, G.InkSoft, tnum = true))
        }
        Spacer(Modifier.weight(1f))
        val fail = (up as? Updater.St.Failed)?.msg.orEmpty()
        val shown = err.ifEmpty { if (st.mode == PMode.UPDATE) fail else "" }
        if (shown.isNotEmpty()) {
            Text(shown, style = ts(13.sp, W6, BanInk), modifier = Modifier.padding(bottom = 10.dp), maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        if (ban) {
            Text("지금 버전 ${st.current}", style = ts(13.sp, W5, G.InkSoft, tnum = true), modifier = Modifier.align(Alignment.CenterHorizontally).padding(bottom = 12.dp))
        }
        if (!downloading) {
            val label = when {
                ban -> "끝내기"
                st.mode == PMode.STALE -> if (busy) "확인 중…" else "다시 확인"
                else -> if (busy) "확인 중…" else "지금 업데이트"
            }
            Pill(label, Modifier.fillMaxWidth(), primary = !ban, height = 52.dp, enabled = !busy) {
                err = ""
                when {
                    ban -> (ctx as? Activity)?.finishAffinity()
                    st.mode == PMode.STALE -> scope.launch {
                        busy = true
                        Policy.check()
                        busy = false
                        if (Policy.state.mode == PMode.STALE) err = "아직 확인하지 못했어요. 인터넷 연결을 확인해 주세요"
                    }
                    else -> scope.launch {
                        busy = true
                        if (Updater.state !is Updater.St.Available) Updater.check(ctx)
                        busy = false
                        when (Updater.state) {
                            is Updater.St.Available -> Updater.update(ctx)
                            is Updater.St.Latest -> err = "받을 새 버전이 아직 없어요. 잠시 뒤 다시 시도해 주세요"
                            else -> Unit
                        }
                    }
                }
            }
        }
    }
}

/** 4일 넘게 버전 확인을 못 함 → 위쪽 노란 알림(누르면 다시 확인). */
@Composable
fun PolicyBanner(st: PolicyState, modifier: Modifier = Modifier) {
    val scope = rememberCoroutineScope()
    Row(
        modifier.padding(horizontal = 16.dp).fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Color(0xFFFFF7E6))
            .clickable { scope.launch { Policy.check() } }
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(Color(0xFFF5A524)))
        Spacer(Modifier.width(10.dp))
        Text(
            "버전 확인을 못 한 지 오래됐어요 · ${st.daysLeft}일 안에 인터넷에 연결해 주세요",
            style = ts(12.5.sp, W6, Color(0xFF7A5200), lineHeight = 18.sp), modifier = Modifier.weight(1f),
        )
        Spacer(Modifier.width(8.dp))
        Text("다시 확인", style = ts(12.5.sp, W7, Color(0xFFB07600)))
    }
}
