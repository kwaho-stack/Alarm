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
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * 데스크톱 카드 그림자(box-shadow: 0 1px 2px .04, 0 8px 24px .07)와 같은 모양으로 그림(휴대폰은 조금 더 진하게).
 * 안드로이드 기본 그림자(elevation)는 기기 설정에 따라 아주 옅어져 흰 바탕에서 상자가 잘 안 보였음.
 * elevation 10dp = 데스크톱 카드와 같은 크기, 작게 주면 그만큼 줄임.
 */
fun Modifier.softShadow(shape: Shape, elevation: Dp = 10.dp): Modifier = drawBehind {
    val k = elevation.toPx() / 10.dp.toPx()
    shadowLayer(shape, dy = 1.dp.toPx() * k, blur = 2.dp.toPx() * k, alpha = 0.05f)
    shadowLayer(shape, dy = 8.dp.toPx() * k, blur = 24.dp.toPx() * k, alpha = 0.10f)
}

/** 흐린 그림자 한 겹: 모양을 조금씩 키운·줄인 판을 여러 장 겹쳐 가장자리가 부드럽게 옅어지게. */
private fun DrawScope.shadowLayer(shape: Shape, dy: Float, blur: Float, alpha: Float) {
    val steps = 12
    val a = alpha / steps
    for (i in 0 until steps) {
        val s = blur * ((i + 0.5f) / steps - 0.5f)   // -blur/2 … +blur/2
        val w = size.width + 2 * s
        val h = size.height + 2 * s
        if (w <= 0f || h <= 0f) continue
        val outline = shape.createOutline(Size(w, h), layoutDirection, this)
        translate(-s, -s + dy) { drawOutline(outline, G.Shadow.copy(alpha = a)) }
    }
}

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

/** iOS 같은 켜기/끄기 스위치(51×31, small 이면 40×24). */
@Composable
fun Switch(on: Boolean, onChange: (Boolean) -> Unit, modifier: Modifier = Modifier, small: Boolean = false) {
    val w = if (small) 40.dp else 51.dp
    val h = if (small) 24.dp else 31.dp
    val k = h - 4.dp
    val x by animateDpAsState(if (on) w - k - 2.dp else 2.dp, tween(200), label = "sw")
    val c by animateColorAsState(if (on) G.Accent else Color(0xFFE3E3E8), tween(200), label = "swc")
    Box(
        modifier
            .size(w, h)
            .clip(CircleShape)
            .background(c)
            .clickable(remember { MutableInteractionSource() }, indication = null) { onChange(!on) },
    ) {
        Box(
            Modifier
                .offset(x = x, y = 2.dp)
                .size(k)
                .shadow(if (small) 2.dp else 3.dp, CircleShape)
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
