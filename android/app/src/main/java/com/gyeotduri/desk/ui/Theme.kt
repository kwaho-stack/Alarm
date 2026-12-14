package com.gyeotduri.desk.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.gyeotduri.desk.R

// 데스크톱 곁두리 데스크(app/ui/style.css)와 같은 색
object G {
    val Bg = Color.White
    val Surface2 = Color(0xFFF4F4F5)
    val Ink = Color(0xFF171717)
    val InkSoft = Color(0x9C37383C)      // rgba(55,56,60,.61)
    val InkFaint = Color(0x4737383C)     // .28
    val Line = Color(0x3870737C)         // rgba(112,115,124,.22)
    val LineSoft = Color(0x2470737C)     // .14
    val FillStrong = Color(0x2970737C)   // .16
    val Accent = Color(0xFF8B6DFF)
    val AccentPress = Color(0xFF7857F5)
    val AccentSoft = Color(0xFFF0EBFF)
    val AccentTint = Color(0x1F8B6DFF)   // rgba(139,109,255,.12)
    val Sun = Color(0xFFE5647A)
    val Sat = Color(0xFF5B7FF0)
    val Cell = Color(0xFFF7F7FA)
    val CellOut = Color(0xFFFBFBFC)
    val Red = Color(0xFFE5647A)
    val RedSoft = Color(0xFFFDEEF1)
    val Green = Color(0xFF1F9D63)
    val Shadow = Color(0xFF1C1B33)
}

/** 일정 색: 연한 바탕(cb) + 진한 글씨(cf). 프리즘은 바탕이 무지개. */
class EvColor(val cb: Color, val cf: Color, val brush: Brush? = null)

private val PRISM_STOPS = listOf(Color(0xFFFDD9DC), Color(0xFFFCE8C8), Color(0xFFD3EFDD), Color(0xFFD6E2FD), Color(0xFFE6DBFE))
private val PRISM = Brush.horizontalGradient(PRISM_STOPS)
val PRISM_DOT = Brush.sweepGradient(
    listOf(Color(0xFFFFB3BD), Color(0xFFFFD59E), Color(0xFFB9ECC6), Color(0xFFB5CFFF), Color(0xFFD8C2FF), Color(0xFFFFB3BD))
)

fun evColor(name: String): EvColor = when (name) {
    "green" -> EvColor(Color(0xFFD6F0E4), Color(0xFF1F9D63))
    "amber" -> EvColor(Color(0xFFFCEAD2), Color(0xFFD9822B))
    "blue" -> EvColor(Color(0xFFDBE5FD), Color(0xFF4A6FE3))
    "red" -> EvColor(Color(0xFFFBE0E4), Color(0xFFE0566E))
    "pink" -> EvColor(Color(0xFFF8DBED), Color(0xFFCC4A97))
    "teal" -> EvColor(Color(0xFFD1ECEB), Color(0xFF138A84))
    "prism" -> EvColor(Color(0xFFE6DBFE), Color(0xFF6650D8), PRISM)
    else -> EvColor(Color(0xFFE6DFFE), Color(0xFF7857F5))
}

/** 여러 날 막대 색: 바탕은 흰색 쪽으로 35% · 글씨는 검정 쪽으로 18%(위젯 barBg·barFg 와 같음). */
fun barColor(c: EvColor): EvColor {
    fun bg(x: Color) = lerp(x, Color.White, 0.35f)
    val brush = if (c.brush != null) Brush.horizontalGradient(PRISM_STOPS.map(::bg)) else null
    return EvColor(bg(c.cb), lerp(c.cf, Color.Black, 0.18f), brush)
}

val COLOR_NAMES = mapOf(
    "" to "보라", "green" to "초록", "amber" to "주황", "blue" to "파랑",
    "red" to "연한 빨강", "pink" to "분홍", "teal" to "청록", "prism" to "프리즘",
)

// 글꼴: 본문 Pretendard, 큰 제목 Wanted Sans — 굵기마다 따로 만든 글꼴 파일
// (가변 글꼴 하나로는 휴대폰에서 굵기가 안 먹어 모두 보통 굵기로 보였음)
val Pretendard = FontFamily(
    Font(R.font.pretendard_400, FontWeight.W400),
    Font(R.font.pretendard_500, FontWeight.W500),
    Font(R.font.pretendard_600, FontWeight.W600),
    Font(R.font.pretendard_700, FontWeight.W700),
    Font(R.font.pretendard_800, FontWeight.W800),
)
val WantedSans = FontFamily(
    Font(R.font.wanted_sans_600, FontWeight.W600),
    Font(R.font.wanted_sans_800, FontWeight.W800),
)

fun ts(
    size: TextUnit,
    weight: FontWeight = FontWeight.W500,
    color: Color = G.Ink,
    family: FontFamily = Pretendard,
    spacing: TextUnit = 0.em,
    tnum: Boolean = false,
    lineHeight: TextUnit = TextUnit.Unspecified,
) = TextStyle(
    fontSize = size, fontWeight = weight, color = color, fontFamily = family, letterSpacing = spacing,
    fontFeatureSettings = if (tnum) "tnum" else null, lineHeight = lineHeight,
)

val W5 = FontWeight.W500
val W6 = FontWeight.W600
val W7 = FontWeight.W700
val W8 = FontWeight.W800

@Composable
fun GyeotTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = G.Accent, onPrimary = Color.White, primaryContainer = G.AccentSoft, onPrimaryContainer = G.AccentPress,
            secondary = G.Accent, onSecondary = Color.White, secondaryContainer = G.AccentSoft,
            background = Color.White, surface = Color.White, surfaceTint = Color.White, onSurface = G.Ink, onSurfaceVariant = G.InkSoft,
            surfaceContainer = Color.White, surfaceContainerLow = Color.White, surfaceContainerHigh = Color.White,
            surfaceContainerHighest = G.Surface2, outline = G.Line, outlineVariant = G.LineSoft,
        ),
        typography = MaterialTheme.typography.let { t ->
            t.copy(
                bodyLarge = t.bodyLarge.copy(fontFamily = Pretendard), bodyMedium = t.bodyMedium.copy(fontFamily = Pretendard),
                bodySmall = t.bodySmall.copy(fontFamily = Pretendard), labelLarge = t.labelLarge.copy(fontFamily = Pretendard),
                labelMedium = t.labelMedium.copy(fontFamily = Pretendard), labelSmall = t.labelSmall.copy(fontFamily = Pretendard),
                titleLarge = t.titleLarge.copy(fontFamily = Pretendard), titleMedium = t.titleMedium.copy(fontFamily = Pretendard),
                titleSmall = t.titleSmall.copy(fontFamily = Pretendard), headlineLarge = t.headlineLarge.copy(fontFamily = Pretendard),
                headlineMedium = t.headlineMedium.copy(fontFamily = Pretendard), headlineSmall = t.headlineSmall.copy(fontFamily = Pretendard),
            )
        },
        content = content,
    )
}
