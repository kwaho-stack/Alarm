package com.gyeotduri.desk

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.gyeotduri.desk.data.Store
import com.gyeotduri.desk.ui.EditorReq
import com.gyeotduri.desk.ui.EventEditor
import com.gyeotduri.desk.ui.GyeotTheme
import com.gyeotduri.desk.ui.LunarEditor
import java.time.LocalDate

/** 일정 고치기·새 일정(음력 일정 포함): 따로 뜨는 새 화면(창 위에 겹치는 창 대신 — 맨 위 줄 깜빡임 없이). */
class EditActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        Store.init(this)
        // 음력 일정 창("" = 새로, id = 고치기)
        intent.getStringExtra(K_LUNAR)?.let { lid ->
            setContent {
                GyeotTheme {
                    LunarEditor(lid) { changed ->
                        setResult(if (changed) RESULT_OK else RESULT_CANCELED)
                        finish()
                    }
                }
            }
            return
        }
        val date = intent.getStringExtra(K_DATE)?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
        if (date == null) { finish(); return }
        val req = EditorReq(
            date = date,
            id = intent.getStringExtra(K_ID),
            end = intent.getStringExtra(K_END)?.let { runCatching { LocalDate.parse(it) }.getOrNull() },
            add = intent.getBooleanExtra(K_ADD, false),
        )
        setContent {
            GyeotTheme {
                EventEditor(req) { changed ->
                    setResult(if (changed) RESULT_OK else RESULT_CANCELED)
                    finish()
                }
            }
        }
    }

    companion object {
        private const val K_DATE = "date"
        private const val K_ID = "id"
        private const val K_END = "end"
        private const val K_ADD = "add"
        private const val K_LUNAR = "lunar"

        fun intent(ctx: Context, r: EditorReq): Intent = Intent(ctx, EditActivity::class.java)
            .putExtra(K_DATE, r.date.toString())
            .putExtra(K_ID, r.id)
            .putExtra(K_END, r.end?.toString())
            .putExtra(K_ADD, r.add)

        fun lunarIntent(ctx: Context, id: String): Intent = Intent(ctx, EditActivity::class.java).putExtra(K_LUNAR, id)
    }
}
