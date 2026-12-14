package com.gyeotduri.desk.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import com.gyeotduri.desk.MainActivity
import com.gyeotduri.desk.R
import com.gyeotduri.desk.core.Painter
import com.gyeotduri.desk.core.WFont
import com.gyeotduri.desk.core.WidgetSpec
import com.gyeotduri.desk.core.drawCalWidget
import com.gyeotduri.desk.data.Store
import java.time.LocalDate
import java.time.YearMonth
import java.util.concurrent.Executors

/**
 * 홈 화면 캘린더 위젯(A안). 한 달을 그림 한 장으로 그리고(core/WidgetDraw.kt), 그 위에 누르는 자리를 겹침.
 * 어디를 눌러도 → 앱을 열고 위젯에 보이던 달 캘린더로 · ‹ › → 위젯 안에서 달 넘기기.
 * 넘겨 둔 달은 그날 하루만 유지(날짜가 바뀌면 이번 달로 돌아옴).
 * 일정이 바뀌면(앱에서 고침 · 동기화) Store.onChange 로 곧바로 다시 그림. 날짜 바뀜은 30분마다 확인.
 */
class CalWidget : AppWidgetProvider() {

    override fun onUpdate(ctx: Context, mgr: AppWidgetManager, ids: IntArray) {
        val r = goAsync()
        worker.execute { try { ids.forEach { draw(ctx, mgr, it) } } finally { r.finish() } }
    }

    override fun onAppWidgetOptionsChanged(ctx: Context, mgr: AppWidgetManager, id: Int, newOptions: Bundle) {
        val r = goAsync()
        worker.execute { try { draw(ctx, mgr, id) } finally { r.finish() } }
    }

    override fun onDeleted(ctx: Context, ids: IntArray) {
        val e = prefs(ctx).edit()
        ids.forEach { e.remove("ym_$it"); e.remove("day_$it"); e.remove("off_$it") }
        e.apply()
    }

    override fun onReceive(ctx: Context, intent: Intent) {
        val id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID)
        // ‹ › : 보이는 달을 한 달 앞뒤로(오늘 날짜와 함께 적어 둠 → 날짜가 바뀌면 이번 달로)
        if ((intent.action == ACT_PREV || intent.action == ACT_NEXT) && id != AppWidgetManager.INVALID_APPWIDGET_ID) {
            val r = goAsync()
            worker.execute {
                try {
                    val step = if (intent.action == ACT_PREV) -1L else 1L
                    val ym = shownMonth(ctx, id, LocalDate.now()).plusMonths(step)
                    prefs(ctx).edit().putString("ym_$id", ym.toString()).putString("day_$id", LocalDate.now().toString()).apply()
                    draw(ctx, AppWidgetManager.getInstance(ctx), id)
                } finally { r.finish() }
            }
            return
        }
        super.onReceive(ctx, intent)
    }

    companion object {
        private const val ACT_PREV = "com.gyeotduri.desk.widget.PREV"
        private const val ACT_NEXT = "com.gyeotduri.desk.widget.NEXT"
        const val EXTRA_DATE = "open_date"      // 그 날 열기
        const val EXTRA_MONTH = "open_month"    // 그 달 보기
        const val EXTRA_ADD = "open_add"        // 새 일정
        private val worker = Executors.newSingleThreadExecutor()
        private val CELL_IDS = intArrayOf(
            R.id.c0, R.id.c1, R.id.c2, R.id.c3, R.id.c4, R.id.c5, R.id.c6, R.id.c7, R.id.c8, R.id.c9, R.id.c10, R.id.c11,
            R.id.c12, R.id.c13, R.id.c14, R.id.c15, R.id.c16, R.id.c17, R.id.c18, R.id.c19, R.id.c20, R.id.c21, R.id.c22,
            R.id.c23, R.id.c24, R.id.c25, R.id.c26, R.id.c27, R.id.c28, R.id.c29, R.id.c30, R.id.c31, R.id.c32, R.id.c33,
            R.id.c34, R.id.c35, R.id.c36, R.id.c37, R.id.c38, R.id.c39, R.id.c40, R.id.c41,
        )
        private val ROW_IDS = intArrayOf(R.id.row0, R.id.row1, R.id.row2, R.id.row3, R.id.row4, R.id.row5)

        private fun prefs(ctx: Context) = ctx.getSharedPreferences("cal_widget", Context.MODE_PRIVATE)

        /** 위젯에 보일 달: ‹ › 로 넘겨 둔 달(오늘 넘긴 것만) · 아니면 이번 달. */
        private fun shownMonth(ctx: Context, id: Int, today: LocalDate): YearMonth {
            val p = prefs(ctx)
            if (p.getString("day_$id", null) != today.toString()) return YearMonth.from(today)
            return p.getString("ym_$id", null)?.let { runCatching { YearMonth.parse(it) }.getOrNull() } ?: YearMonth.from(today)
        }

        /** 일정이 바뀌었을 때 모든 캘린더 위젯 다시 그리기(잠깐 모아서 한 번). */
        @Volatile private var pending = false
        fun refreshAll(ctx: Context) {
            if (pending) return
            pending = true
            val app = ctx.applicationContext
            worker.execute {
                pending = false
                runCatching {
                    val mgr = AppWidgetManager.getInstance(app)
                    mgr.getAppWidgetIds(ComponentName(app, CalWidget::class.java)).forEach { draw(app, mgr, it) }
                }
            }
        }

        private fun draw(ctx: Context, mgr: AppWidgetManager, id: Int) {
            runCatching { drawUnsafe(ctx, mgr, id) }
        }

        private fun drawUnsafe(ctx: Context, mgr: AppWidgetManager, id: Int) {
            Store.init(ctx)
            val today = LocalDate.now()
            val ym = shownMonth(ctx, id, today)
            // 위젯 크기(dp): 세로 화면 기준 = 가장 좁은 폭 × 가장 긴 높이
            val o = mgr.getAppWidgetOptions(id)
            val wDp = o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH).takeIf { it > 0 } ?: 360
            val hDp = o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT).takeIf { it > 0 } ?: 440
            val density = ctx.resources.displayMetrics.density
            // 그림 크기 제한(위젯 그림은 메모리 한도가 있음): 약 150만 화소까지
            val scale = minOf(density, kotlin.math.sqrt(1_500_000f / (wDp * hDp)))
            val bmp = Bitmap.createBitmap((wDp * scale).toInt().coerceAtLeast(1), (hDp * scale).toInt().coerceAtLeast(1), Bitmap.Config.ARGB_8888)
            val cv = Canvas(bmp)
            drawCalWidget(CanvasPainter(ctx, cv, scale), wDp.toFloat(), hDp.toFloat(), ym, Store.cal, Store.holidays, today)

            val rv = RemoteViews(ctx.packageName, R.layout.widget_cal)
            rv.setImageViewBitmap(R.id.img, bmp)
            // 어디를 눌러도(날짜 칸 · 달 이름 · 빈 곳) 그 달 캘린더로 앱 열기
            val rows = WidgetSpec.rows(ym)
            ROW_IDS.forEachIndexed { r, rid -> rv.setViewVisibility(rid, if (r < rows) View.VISIBLE else View.GONE) }
            val month = open(ctx, id * 100 + 90, EXTRA_MONTH, ym.toString())
            rv.setOnClickPendingIntent(R.id.root, month)
            for (i in 0 until rows * 7) rv.setOnClickPendingIntent(CELL_IDS[i], month)
            rv.setOnClickPendingIntent(R.id.head, month)
            rv.setOnClickPendingIntent(R.id.dow, month)
            rv.setOnClickPendingIntent(R.id.prev, step(ctx, id, ACT_PREV))
            rv.setOnClickPendingIntent(R.id.next, step(ctx, id, ACT_NEXT))
            mgr.updateAppWidget(id, rv)
        }

        private fun step(ctx: Context, id: Int, action: String): PendingIntent {
            val i = Intent(ctx, CalWidget::class.java).setAction(action)
                .setData(Uri.parse("gyeot://widget/$action/$id"))   // 위젯·방향마다 다른 PendingIntent 가 되게
                .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
            return PendingIntent.getBroadcast(ctx, id * 10 + (if (action == ACT_PREV) 1 else 2), i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }

        private fun open(ctx: Context, req: Int, key: String, value: String): PendingIntent {
            val i = Intent(ctx, MainActivity::class.java)
                .setAction("com.gyeotduri.desk.OPEN.$key")
                .setData(Uri.parse("gyeot://widget/$key/$value"))   // 칸마다 다른 PendingIntent 가 되게
                .putExtra(key, value)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            return PendingIntent.getActivity(ctx, req, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }
    }
}

/** core 의 Painter 를 안드로이드 Canvas 로(dp × scale). */
private class CanvasPainter(ctx: Context, private val cv: Canvas, private val s: Float) : Painter {
    private val faces: Map<WFont, Typeface> = mapOf(
        WFont.P500 to R.font.pretendard_500, WFont.P600 to R.font.pretendard_600, WFont.P700 to R.font.pretendard_700,
        WFont.P800 to R.font.pretendard_800, WFont.TITLE to R.font.wanted_sans_800,
    ).mapValues { (_, res) -> runCatching { ctx.resources.getFont(res) }.getOrDefault(Typeface.DEFAULT_BOLD) }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND }
    private val txt = Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG)

    override fun rect(l: Float, t: Float, r: Float, b: Float, rl: Float, rr: Float, colors: IntArray) {
        val a = rl * s; val c = rr * s
        val path = Path().apply {
            addRoundRect(RectF(l * s, t * s, r * s, b * s), floatArrayOf(a, a, c, c, c, c, a, a), Path.Direction.CW)
        }
        fill.shader = if (colors.size > 1) LinearGradient(l * s, 0f, r * s, 0f, colors, null, Shader.TileMode.CLAMP) else null
        fill.color = colors[0]
        cv.drawPath(path, fill)
        fill.shader = null
    }

    override fun circle(cx: Float, cy: Float, radius: Float, color: Int) {
        fill.color = color
        cv.drawCircle(cx * s, cy * s, radius * s, fill)
    }

    override fun line(x0: Float, y0: Float, x1: Float, y1: Float, color: Int, width: Float) {
        stroke.color = color
        stroke.strokeWidth = maxOf(1f, s * width)
        cv.drawLine(x0 * s, y0 * s, x1 * s, y1 * s, stroke)
    }

    private fun setText(size: Float, font: WFont, color: Int) {
        txt.typeface = faces[font]
        txt.textSize = size * s
        txt.color = color
    }

    override fun text(s0: String, x: Float, baseline: Float, size: Float, font: WFont, color: Int, align: Int, clipR: Float) {
        setText(size, font, color)
        val w = txt.measureText(s0)
        val x0 = if (align == 1) x * s - w / 2f else x * s
        if (clipR > 0f) {
            cv.save()
            cv.clipRect(0f, 0f, clipR * s, cv.height.toFloat())
            cv.drawText(s0, x0, baseline * s, txt)
            cv.restore()
        } else cv.drawText(s0, x0, baseline * s, txt)
    }

    override fun width(s0: String, size: Float, font: WFont): Float {
        setText(size, font, 0)
        return txt.measureText(s0) / s
    }
}
