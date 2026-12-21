package com.gyeotduri.desk.update

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * 앱 안 업데이트 — 윈도우 프로그램과 같은 방식.
 * 빌드할 때마다 GitHub 릴리스 'android-latest'(고정 주소)에 latest.json · gyeotduri.apk 를 올리고,
 * 앱은 latest.json 의 versionCode 가 지금보다 크면 APK 를 받아(SHA-256 확인) 안드로이드 설치 창을 띄움.
 */
object Updater {
    private const val BASE = "https://github.com/kwaho-stack/Alarm/releases/download/android-latest/"

    sealed interface St {
        data object Idle : St
        data object Checking : St
        data object Latest : St
        data class Available(val ver: String) : St
        data class Down(val pct: Int) : St
        data class Failed(val msg: String) : St
    }

    var state by mutableStateOf<St>(St.Idle)
        private set

    private data class Latest(val code: Long, val ver: String, val file: String, val size: Long, val sha: String)
    private var latest: Latest? = null
    private var checked = false

    @Suppress("DEPRECATION")
    private fun installedCode(ctx: Context): Long = runCatching {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else pi.versionCode.toLong()
    }.getOrDefault(0L)

    fun installedName(ctx: Context): String =
        runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull() ?: "-"

    /** 앱을 켤 때 한 번만 확인. */
    suspend fun checkOnce(ctx: Context) {
        if (checked) return
        checked = true
        check(ctx)
    }

    suspend fun check(ctx: Context) {
        if (state is St.Down) return
        state = St.Checking
        val l = runCatching { withContext(Dispatchers.IO) { fetchLatest() } }.getOrNull()
        if (l == null) { state = St.Failed("새 버전을 확인하지 못했어요"); return }
        latest = l
        state = if (l.code > installedCode(ctx)) St.Available(l.ver) else St.Latest
    }

    private fun fetchLatest(): Latest {
        val o = JSONObject(get(BASE + "latest.json").use { it.inputStream.bufferedReader().readText() })
        return Latest(
            o.getLong("versionCode"), o.getString("version"), o.optString("file", "gyeotduri.apk"),
            o.optLong("size"), o.optString("sha256").lowercase(),
        )
    }

    internal class Conn(val c: HttpURLConnection) : AutoCloseable {
        val inputStream get() = c.inputStream
        override fun close() = c.disconnect()
    }

    internal fun get(url: String): Conn {
        var u = URL(url)
        repeat(5) {   // GitHub 릴리스 파일은 다른 주소로 넘겨줌
            val c = (u.openConnection() as HttpURLConnection).apply {
                connectTimeout = 15_000; readTimeout = 30_000; useCaches = false
                instanceFollowRedirects = false
                setRequestProperty("Cache-Control", "no-cache")
            }
            val code = c.responseCode
            if (code in 300..399) {
                val loc = c.getHeaderField("Location") ?: error("redirect")
                c.disconnect(); u = URL(u, loc); return@repeat
            }
            if (code != 200) { c.disconnect(); error("HTTP $code") }
            return Conn(c)
        }
        error("too many redirects")
    }

    /** 받기 → 확인 → 설치 창. */
    suspend fun update(ctx: Context) {
        val l = latest ?: return check(ctx)
        val app = ctx.applicationContext
        // 처음 한 번은 '이 앱에서 설치 허용'을 켜야 함 → 그 설정 화면으로
        if (Build.VERSION.SDK_INT >= 26 && !app.packageManager.canRequestPackageInstalls()) {
            runCatching {
                ctx.startActivity(
                    Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + app.packageName))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            }
            state = St.Failed("‘이 출처 허용’을 켠 뒤 다시 확인해 주세요")
            return
        }
        state = St.Down(0)
        val file = runCatching { withContext(Dispatchers.IO) { download(app, l) } }.getOrNull()
        if (file == null) { state = St.Failed("새 버전을 받지 못했어요"); return }
        val ok = runCatching { withContext(Dispatchers.IO) { install(app, file) } }.isSuccess
        state = if (ok) St.Available(l.ver) else St.Failed("설치를 시작하지 못했어요")
    }

    private fun download(ctx: Context, l: Latest): File {
        val dir = File(ctx.cacheDir, "update").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        val f = File(dir, "gyeotduri-${l.code}.apk")
        val md = MessageDigest.getInstance("SHA-256")
        get(BASE + l.file).use { conn ->
            val total = l.size.takeIf { it > 0 } ?: conn.c.contentLengthLong
            var got = 0L
            var last = -1
            conn.inputStream.use { inp ->
                f.outputStream().use { out ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = inp.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n); md.update(buf, 0, n); got += n
                        val pct = if (total > 0) ((got * 100) / total).toInt().coerceIn(0, 100) else 0
                        if (pct != last) { last = pct; state = St.Down(pct) }
                    }
                }
            }
        }
        val sha = md.digest().joinToString("") { "%02x".format(it) }
        if (l.sha.isNotEmpty() && sha != l.sha) { f.delete(); error("sha256 mismatch") }
        return f
    }

    private fun install(ctx: Context, f: File) {
        val pi = ctx.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(ctx.packageName)
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            s.openWrite("app.apk", 0, f.length()).use { out ->
                f.inputStream().use { it.copyTo(out) }
                s.fsync(out)
            }
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            val sender = PendingIntent.getBroadcast(ctx, id, Intent(ctx, InstallReceiver::class.java), flags).intentSender
            s.commit(sender)
        }
    }

    internal fun failed(msg: String) { state = St.Failed(msg) }
}

/** 설치 진행 알림: 사용자 확인이 필요하면 안드로이드 설치 창을 띄움. */
class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                val confirm = if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                else @Suppress("DEPRECATION") intent.getParcelableExtra(Intent.EXTRA_INTENT)
                confirm?.let { runCatching { ctx.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } }
            }
            PackageInstaller.STATUS_SUCCESS -> Unit   // 새 버전으로 바뀌며 앱이 다시 시작됨
            PackageInstaller.STATUS_FAILURE_ABORTED -> Unit   // 취소
            else -> Updater.failed("설치하지 못했어요")
        }
    }
}
