package com.gyeotduri.desk.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** 데스크톱 카드 그림자(0 1 2 .04, 0 8 24 .07)에 가깝게. */
fun Modifier.softShadow(shape: Shape, elevation: Dp = 10.dp) =
    shadow(elevation, shape, clip = false, ambientColor = G.Shadow.copy(alpha = 0.10f), spotColor = G.Shadow.copy(alpha = 0.16f))

/** 흰 카드(둥근 20 + 옅은 그림자). */
@Composable
fun Card(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val shape = RoundedCornerShape(20.dp)
    Box(modifier.softShadow(shape).clip(shape).background(Color.White), content = content)
}

/** 누르면 살짝 작아지는(애플처럼) 클릭. 물결 효과 없음. */
@Composable
fun Modifier.press(enabled: Boolean = true, onClick: () -> Unit): Modifier {
    val src = remember { MutableInteractionSource() }
    val pressed by src.collectIsPressedAsState()
    val s by androidx.compose.animation.core.animateFloatAsState(if (pressed) 0.96f else 1f, tween(120), label = "press")
    return this.scale(s).clickable(src, indication = null, enabled = enabled, onClick = onClick)
}

/** 회색 알약 버튼(데스크톱 '오늘'·'취소'와 같은 모양). */
@Composable
fun Pill(
    text: String, modifier: Modifier = Modifier, primary: Boolean = false, danger: Boolean = false,
    height: Dp = 30.dp, enabled: Boolean = true, onClick: () -> Unit,
) {
    val bg = when { primary -> G.Accent; else -> G.Surface2 }
    val fg = when { primary -> Color.White; danger -> G.Red; else -> G.Ink }
    Box(
        modifier
            .press(enabled, onClick)
            .clip(RoundedCornerShape(if (height > 34.dp) 12.dp else 9.dp))
            .background(bg)
            .height(height)
            .padding(horizontal = 14.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, style = ts(if (height > 34.dp) 15.sp else 13.sp, W6, if (enabled) fg else fg.copy(alpha = 0.4f))) }
}

/** iOS 같은 켜기/끄기 스위치(51×31). */
@Composable
fun Switch(on: Boolean, onChange: (Boolean) -> Unit, modifier: Modifier = Modifier) {
    val x by animateDpAsState(if (on) 22.dp else 2.dp, tween(200), label = "sw")
    val c by animateColorAsState(if (on) G.Accent else Color(0xFFE3E3E8), tween(200), label = "swc")
    Box(
        modifier
            .size(51.dp, 31.dp)
            .clip(CircleShape)
            .background(c)
            .clickable(remember { MutableInteractionSource() }, indication = null) { onChange(!on) },
    ) {
        Box(
            Modifier
                .offset(x = x, y = 2.dp)
                .size(27.dp)
                .shadow(3.dp, CircleShape)
                .background(Color.White, CircleShape),
        )
    }
}

/** 일정 색 점(목록용): 연한 바탕 + 진한 테두리. */
@Composable
fun ColorDot(color: String, size: Dp = 10.dp) {
    val c = evColor(color)
    val m = Modifier.size(size).clip(CircleShape)
    if (color == "prism") Box(m.background(PRISM_DOT))
    else Box(m.background(c.cb).border(1.5.dp, c.cf, CircleShape))
}
