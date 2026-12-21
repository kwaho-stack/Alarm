package com.gyeotduri.desk.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp

/** 데스크톱과 같은 선 아이콘(SVG path 그대로, 24×24). 색은 Icon(tint)로 칠함. */
private fun stroke(width: Float, vararg paths: String): ImageVector {
    val b = ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
    for (p in paths) {
        b.addPath(
            pathData = addPathNodes(p), fill = null, stroke = SolidColor(Color.Black), strokeLineWidth = width,
            strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round,
        )
    }
    return b.build()
}

object Ico {
    val Prev = stroke(2f, "M15 6l-6 6 6 6")
    val Next = stroke(2f, "M9 6l6 6-6 6")
    val Plus = stroke(2.4f, "M12 5v14M5 12h14")
    val Close = stroke(2f, "M6 6l12 12M18 6L6 18")
    val Chevron = stroke(2.2f, "M9 6l6 6-6 6")
    val Down = stroke(2.4f, "M6 9l6 6 6-6")
    val Up = stroke(2.4f, "M6 15l6-6 6 6")
    val Swap = stroke(2.2f, "M5.5 9A7.5 7.5 0 0 1 19 8", "M19.5 4v4.5H15", "M18.5 15A7.5 7.5 0 0 1 5 16", "M4.5 20v-4.5H9")
    val Home = stroke(1.8f, "M3.5 10.5 12 3.5l8.5 7", "M5.5 9v10.5h4.5v-6h4v6h4.5V9")
    val HomeOn = stroke(2.1f, "M3.5 10.5 12 3.5l8.5 7", "M5.5 9v10.5h4.5v-6h4v6h4.5V9")
    val Cal = stroke(1.8f, "M6.5 5h11a3 3 0 0 1 3 3v9.5a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z", "M3.5 10h17", "M8 3v4", "M16 3v4")
    val CalOn = stroke(2.1f, "M6.5 5h11a3 3 0 0 1 3 3v9.5a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z", "M3.5 10h17", "M8 3v4", "M16 3v4")
    val Bell = stroke(2.2f, "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9", "M10.3 21a1.94 1.94 0 0 0 3.4 0")
    val Trash = stroke(1.8f, "M4 7h16", "M10 11v6", "M14 11v6", "M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12", "M9 7V4h6v3")
    val Check = stroke(2.6f, "M5 12.5l4.5 4.5L19 7.5")
    val Moon = stroke(2f, "M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z")
    val Clock = stroke(2f, "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7.5v4.5l3 2")
    val Memo = stroke(1.8f, "M7 3.5h10a2.5 2.5 0 0 1 2.5 2.5v12a2.5 2.5 0 0 1-2.5 2.5H7A2.5 2.5 0 0 1 4.5 18V6A2.5 2.5 0 0 1 7 3.5z", "M8.5 9h7", "M8.5 13h7", "M8.5 17h4")
    val MemoOn = stroke(2.1f, "M7 3.5h10a2.5 2.5 0 0 1 2.5 2.5v12a2.5 2.5 0 0 1-2.5 2.5H7A2.5 2.5 0 0 1 4.5 18V6A2.5 2.5 0 0 1 7 3.5z", "M8.5 9h7", "M8.5 13h7", "M8.5 17h4")
    val Pin = stroke(1.9f, "M9 4h6l-1 6 3 3H7l3-3-1-6z", "M12 13v7")
    val Download = stroke(2f, "M12 3v12M7 10l5 5 5-5", "M5 20h14")
    val Ban = stroke(2f, "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17z", "M6 6l12 12")
    val Retry = stroke(2f, "M20 12a8 8 0 1 1-2.34-5.66", "M20 4v5h-5")
    val Search = stroke(2f, "M11 17.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z", "M20 20l-4.2-4.2")
    val Repeat = stroke(2f, "M17 2.5l3 3-3 3", "M4 11.5v-1a5 5 0 0 1 5-5h11", "M7 21.5l-3-3 3-3", "M20 12.5v1a5 5 0 0 1-5 5H4")
}
