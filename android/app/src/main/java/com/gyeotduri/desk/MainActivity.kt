package com.gyeotduri.desk

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.gyeotduri.desk.alarm.Alarms
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.data.Store
import com.gyeotduri.desk.update.Policy
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.launch
import com.gyeotduri.desk.ui.GyeotApp
import com.gyeotduri.desk.ui.Nav
import com.gyeotduri.desk.ui.OpenReq
import com.gyeotduri.desk.widget.CalWidget
import java.time.LocalDate
import java.time.YearMonth

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 화면 끝까지(상태줄·내비게이션 줄 뒤까지) 그리고, 아이콘은 늘 어둡게(흰 바탕)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        Store.init(this)
        Cloud.init(this)
        Policy.init(this)          // 이전 버전 막기(막혔으면 동기화도 멈춤)
        Alarms.schedule(this)
        // 일정이 바뀌면 홈 화면 위젯도 다시 그림
        Store.onChange = { CalWidget.refreshAll(applicationContext) }
        CalWidget.refreshAll(applicationContext)
        // 화면에 있는 동안 클라우드 동기화(1분마다 + 고칠 때마다)
        lifecycleScope.launch { repeatOnLifecycle(Lifecycle.State.STARTED) { Cloud.loop() } }
        // 화면에 돌아올 때마다 + 3시간마다 이 버전을 막았는지 확인
        lifecycleScope.launch { repeatOnLifecycle(Lifecycle.State.STARTED) { Policy.loop() } }
        setContent { GyeotApp() }
        if (savedInstanceState == null) fromWidget(intent)
    }

    /** 앱을 내리면 아직 안 올린 메모를 바로 올림(화면에 없을 땐 동기화가 멈추므로). */
    override fun onStop() {
        super.onStop()
        if (Cloud.softPending) lifecycleScope.launch { Cloud.flushNow() }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        fromWidget(intent)
    }

    /** 위젯에서 누른 것: 그 날 열기 · 그 달 보기 · 새 일정. */
    private fun fromWidget(i: Intent?) {
        i ?: return
        val req = runCatching {
            i.getStringExtra(CalWidget.EXTRA_DATE)?.let { OpenReq(LocalDate.parse(it), null, false) }
                ?: i.getStringExtra(CalWidget.EXTRA_ADD)?.let { OpenReq(LocalDate.parse(it), null, false, add = true) }
                ?: i.getStringExtra(CalWidget.EXTRA_MONTH)?.let { OpenReq(YearMonth.parse(it).atDay(1), null, false, monthOnly = true) }
        }.getOrNull() ?: return
        Nav.pending = req
    }
}
