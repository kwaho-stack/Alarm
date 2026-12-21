package com.gyeotduri.desk.update

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.gyeotduri.desk.core.PMode
import com.gyeotduri.desk.core.POLICY_KEY
import com.gyeotduri.desk.core.PolicyState
import com.gyeotduri.desk.core.PolicyStore
import com.gyeotduri.desk.core.policyCompute
import com.gyeotduri.desk.core.policyReceived
import com.gyeotduri.desk.data.Cloud
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File

/**
 * 이전 버전 막기 — 앱을 켤 때 · 화면에 돌아올 때 · 3시간마다 서버 설정(policy.json)을 확인.
 * 막힌 버전이면 화면 전체를 덮고(ui/BlockScreen) 계정 동기화를 멈춤.
 */
object Policy {
    private const val URL = "https://github.com/kwaho-stack/Alarm/releases/download/policy/policy.json"
    private const val EVERY = 3 * 3600_000L

    var state by mutableStateOf(PolicyState(PMode.OK, ""))
        private set

    private var file: File? = null
    private var store = PolicyStore()
    private var cur = ""
    private val lock = Mutex()

    fun init(ctx: Context) {
        if (file != null) return
        file = File(ctx.applicationContext.noBackupFilesDir, "policy.json")
        cur = Updater.installedName(ctx)
        store = PolicyStore.parse(runCatching { file!!.takeIf { it.exists() }?.readText() }.getOrNull())
        if (store.first == 0L) { store.first = System.currentTimeMillis(); save() }
        publish()
    }

    private fun save() { runCatching { file?.writeText(store.toJson()) } }

    private fun publish() {
        state = policyCompute(store, POLICY_KEY, cur, System.currentTimeMillis())
        Cloud.halted = state.blocked
    }

    /** 서버 설정 한 번 확인. */
    suspend fun check() = lock.withLock {
        if (file == null) return@withLock
        val pol = runCatching {
            withContext(Dispatchers.IO) { JSONObject(Updater.get(URL + "?t=" + System.currentTimeMillis()).use { it.inputStream.bufferedReader().readText() }) }
        }.getOrNull()
        if (pol != null) {
            policyReceived(store, pol, POLICY_KEY, cur, System.currentTimeMillis())
            withContext(Dispatchers.IO) { save() }
        }
        val was = state.blocked
        publish()
        if (was && !state.blocked) Cloud.requestSync()   // 풀림 → 밀린 동기화
    }

    /** 앱이 화면에 있는 동안. */
    suspend fun loop() {
        while (true) {
            check()
            delay(EVERY)
        }
    }
}
