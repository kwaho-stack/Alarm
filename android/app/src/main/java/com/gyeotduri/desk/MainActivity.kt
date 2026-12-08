package com.gyeotduri.desk

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.gyeotduri.desk.alarm.Alarms
import com.gyeotduri.desk.data.Cloud
import com.gyeotduri.desk.data.Store
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.launch
import com.gyeotduri.desk.ui.GyeotApp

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
        Alarms.schedule(this)
        // 화면에 있는 동안 클라우드 동기화(1분마다 + 고칠 때마다)
        lifecycleScope.launch { repeatOnLifecycle(Lifecycle.State.STARTED) { Cloud.loop() } }
        setContent { GyeotApp() }
    }
}
