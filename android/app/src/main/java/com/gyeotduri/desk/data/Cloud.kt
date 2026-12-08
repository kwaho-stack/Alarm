package com.gyeotduri.desk.data

import android.app.Activity
import android.content.Context
import android.graphics.BitmapFactory
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.gyeotduri.desk.core.Canon
import com.gyeotduri.desk.core.LiveSession
import com.gyeotduri.desk.core.RemoteDoc
import com.gyeotduri.desk.core.SyncState
import com.gyeotduri.desk.core.applyRemote
import com.gyeotduri.desk.core.flatEvents
import com.gyeotduri.desk.core.flatLunar
import com.gyeotduri.desk.core.fsEnc
import com.gyeotduri.desk.core.pendingWrites
import com.gyeotduri.desk.core.remoteDoc
import com.gyeotduri.desk.core.tsOf
import com.gyeotduri.desk.core.unflatEvents
import com.gyeotduri.desk.core.unflatLunar
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.LocalTime
import java.time.format.DateTimeFormatter

/**
 * 구글 로그인 + 클라우드 동기화 — 데스크톱 프로그램(cloud.py) · 웹 캘린더와 같은 Firebase 계정 · 같은 일정.
 * 로그인: 안드로이드 계정 고르기(Credential Manager) → 구글 ID 토큰 → Firebase(signInWithIdp) → refresh token 보관.
 * 동기화: Firestore REST(데스크톱과 같은 방식) — 고칠 때마다 + 다른 곳에서 바뀌면 곧바로(실시간 연결, core/Live.kt).
 *        실시간 연결이 안 되는 곳에서는 1분마다.
 */
object Cloud {
    private const val API_KEY = "AIzaSyAVmekAxw5WCusZIYkSl52WI3IUNkbMyJk"   // 웹 앱 공개용 식별자(비밀 아님)
    private const val PROJECT = "gyeot-a4e18"
    /** Firebase 프로젝트의 웹 OAuth 클라이언트(공개 식별자) — 구글 ID 토큰을 이 앞으로 받음. */
    const val WEB_CLIENT_ID = "46595019557-dpbr4e2abeo4scrhrpmtr5ie5k49ucp8.apps.googleusercontent.com"
    private const val FS_ROOT = "projects/$PROJECT/databases/(default)/documents"
    private const val FS_URL = "https://firestore.googleapis.com/v1/$FS_ROOT"
    private const val TOKEN_URL = "https://securetoken.googleapis.com/v1/token?key=$API_KEY"
    private const val IDP_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key=$API_KEY"
    private const val SYNC_EVERY = 60_000L          // 실시간 연결이 안 될 때
    private const val SYNC_EVERY_LIVE = 600_000L    // 실시간 연결 중에도 혹시 몰라 가끔
    private const val LIVE_RENEW = 50 * 60_000L     // 로그인 키(1시간)가 끝나기 전에 연결을 새로 엶
    private const val OVERLAP_S = 10L

    data class Account(val uid: String, val email: String, val name: String, val photo: String)

    sealed interface Sync {
        data object Idle : Sync
        data object Busy : Sync
        data class Ok(val at: String) : Sync
        data class Error(val msg: String) : Sync
    }

    var account by mutableStateOf<Account?>(null)
        private set
    var photo by mutableStateOf<ImageBitmap?>(null)
        private set
    var sync by mutableStateOf<Sync>(Sync.Idle)
        private set
    var signingIn by mutableStateOf(false)
        private set

    private var dir: File? = null
    private var idToken: String? = null
    private var idExp = 0L
    private val lock = Mutex()
    private val kick = Channel<Unit>(Channel.CONFLATED)
    @Volatile private var live = false

    private class CloudError(msg: String, val code: Int = 0) : Exception(msg)

    // ---------- 파일(백업에 안 들어가는 곳) ----------

    fun init(ctx: Context) {
        if (dir != null) return
        dir = ctx.applicationContext.noBackupFilesDir
        account = readAccount()
        photo = runCatching { File(dir, "photo.img").takeIf { it.exists() }?.let { BitmapFactory.decodeFile(it.path)?.asImageBitmap() } }.getOrNull()
        Store.onEdit = { kick.trySend(Unit) }
    }

    private fun file(name: String) = File(dir ?: error("Cloud.init 필요"), name)
    private fun read(name: String): String? = runCatching { file(name).takeIf { it.exists() }?.readText() }.getOrNull()
    private fun write(name: String, text: String) {
        val tmp = file("$name.tmp")
        tmp.writeText(text)
        if (!tmp.renameTo(file(name))) { file(name).writeText(text); tmp.delete() }
    }

    private fun readAccount(): Account? {
        val o = runCatching { JSONObject(read("account.json") ?: return null) }.getOrNull() ?: return null
        if (o.optString("uid").isEmpty() || o.optString("rt").isEmpty()) return null
        return Account(o.optString("uid"), o.optString("email"), o.optString("name"), o.optString("photo"))
    }

    private fun refreshToken(): String =
        runCatching { JSONObject(read("account.json")!!).getString("rt") }.getOrNull() ?: throw CloudError("로그인이 필요해요", 401)

    // ---------- HTTP ----------

    private fun http(method: String, url: String, body: String? = null, form: Boolean = false, token: String? = null): String {
        val c = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = method; connectTimeout = 20_000; readTimeout = 30_000; useCaches = false
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", if (form) "application/x-www-form-urlencoded" else "application/json; charset=utf-8")
            }
        }
        try {
            body?.let { b -> c.outputStream.use { it.write(b.toByteArray(Charsets.UTF_8)) } }
            val code = c.responseCode
            val text = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) {
                val msg = runCatching { JSONObject(text).optJSONObject("error")?.optString("message") }.getOrNull()
                throw CloudError(msg?.takeIf { it.isNotEmpty() } ?: "HTTP $code", code)
            }
            return text
        } catch (e: IOException) {
            throw CloudError("인터넷 연결을 확인해 주세요", -1)
        } finally {
            c.disconnect()
        }
    }

    private fun formOf(vararg kv: Pair<String, String>) = kv.joinToString("&") { (k, v) -> k + "=" + URLEncoder.encode(v, "UTF-8") }

    private fun token(): String {
        val now = System.currentTimeMillis()
        idToken?.let { if (now < idExp - 60_000) return it }
        val r = try {
            JSONObject(http("POST", TOKEN_URL, formOf("grant_type" to "refresh_token", "refresh_token" to refreshToken()), form = true))
        } catch (e: CloudError) {
            if (e.code in listOf(400, 401, 403)) { clearAccount(); throw CloudError("로그인이 만료됐어요. 다시 로그인해 주세요", 401) }
            throw e
        }
        idToken = r.optString("id_token")
        idExp = now + (r.optString("expires_in").toLongOrNull() ?: 3600L) * 1000
        r.optString("refresh_token").takeIf { it.isNotEmpty() && it != refreshToken() }?.let { rt ->
            write("account.json", JSONObject(read("account.json")!!).put("rt", rt).toString())
        }
        return idToken!!
    }

    // ---------- 로그인 · 로그아웃 ----------

    /** 계정 고르기 창 → 로그인. 실패하면 알릴 말을 돌려줌(취소면 null). */
    suspend fun signIn(activity: Activity): String? {
        if (signingIn) return null
        signingIn = true
        try {
            val cm = CredentialManager.create(activity)
            val google = GetGoogleIdOption.Builder()
                .setServerClientId(WEB_CLIENT_ID)
                .setFilterByAuthorizedAccounts(false)
                .setAutoSelectEnabled(false)
                .build()
            val res = try {
                cm.getCredential(activity, GetCredentialRequest.Builder().addCredentialOption(google).build())
            } catch (e: NoCredentialException) {
                // 휴대폰에 구글 계정이 없으면: 구글 로그인 창(계정 추가 포함)
                cm.getCredential(activity, GetCredentialRequest.Builder().addCredentialOption(GetSignInWithGoogleOption.Builder(WEB_CLIENT_ID).build()).build())
            }
            val cred = res.credential
            if (cred !is CustomCredential || cred.type != GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) return "구글 계정을 받지 못했어요"
            val g = GoogleIdTokenCredential.createFrom(cred.data)
            withContext(Dispatchers.IO) { firebaseLogin(g.idToken) }
            requestSync()
            return null
        } catch (e: GetCredentialCancellationException) {
            // 사용자가 닫은 것만 조용히. 계정을 고른 뒤 바로 닫히는 경우([16] Account reauth failed 등)는
            // 대개 Firebase 에 이 앱의 SHA-1 이 등록 안 된 것 → 이유를 보여 줌
            val m = e.message.orEmpty()
            if (m.isEmpty() || m.contains("by the user", ignoreCase = true)) return null
            return "로그인하지 못했어요 ($m)"
        } catch (e: CloudError) {
            return e.message
        } catch (e: Exception) {
            return "로그인하지 못했어요 (" + (e.message ?: e.javaClass.simpleName) + ")"
        } finally {
            signingIn = false
        }
    }

    private fun firebaseLogin(googleIdToken: String) {
        val body = JSONObject()
            .put("postBody", "id_token=$googleIdToken&providerId=google.com")
            .put("requestUri", "http://localhost")
            .put("returnSecureToken", true)
            .put("returnIdpCredential", true)
        val r = JSONObject(http("POST", IDP_URL, body.toString()))
        val uid = r.optString("localId").ifEmpty { throw CloudError("계정 정보를 받지 못했어요") }
        val prev = readAccount()
        val acc = Account(uid, r.optString("email"), r.optString("displayName"), r.optString("photoUrl"))
        write("account.json", JSONObject().put("uid", acc.uid).put("email", acc.email).put("name", acc.name)
            .put("photo", acc.photo).put("rt", r.getString("refreshToken")).toString())
        if (prev?.uid != uid) file("sync.json").delete()   // 다른 계정 → 처음부터 맞춤(이 기기 일정은 새 계정에 합쳐짐)
        idToken = r.optString("idToken")
        idExp = System.currentTimeMillis() + (r.optString("expiresIn").toLongOrNull() ?: 3600L) * 1000
        account = acc
        sync = Sync.Idle
        loadPhoto(acc.photo)
    }

    private fun loadPhoto(url: String) {
        if (url.isEmpty()) { photo = null; return }
        runCatching {
            val bytes = (URL(url).openConnection() as HttpURLConnection).run {
                connectTimeout = 15_000; readTimeout = 15_000
                try { inputStream.use { it.readBytes() } } finally { disconnect() }
            }
            file("photo.img").writeBytes(bytes)
            photo = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
        }
    }

    private fun clearAccount() {
        listOf("account.json", "sync.json", "photo.img").forEach { runCatching { file(it).delete() } }
        idToken = null; idExp = 0
        account = null; photo = null
    }

    /** 로그아웃(이 기기 일정은 그대로 둠). */
    suspend fun signOut(ctx: Context) {
        lock.withLock { withContext(Dispatchers.IO) { clearAccount() } }
        sync = Sync.Idle
        runCatching { CredentialManager.create(ctx).clearCredentialState(ClearCredentialStateRequest()) }
    }

    // ---------- 동기화 ----------

    fun requestSync() { kick.trySend(Unit) }

    /** 앱이 화면에 있는 동안 돌림: 고치면 곧바로(연달아 고치면 모아서) + 실시간 연결로 알림 오면 곧바로. */
    suspend fun loop() = coroutineScope {
        launch { listenLoop() }
        requestSync()
        while (true) {
            val kicked = withTimeoutOrNull(if (live) SYNC_EVERY_LIVE else SYNC_EVERY) { kick.receive() } != null
            if (kicked) { delay(1500); kick.tryReceive() }
            if (account != null) syncNow()
        }
    }

    /** 실시간 연결을 열어 두고, 끊기면 다시(잘 안 되면 점점 길게 쉬었다가, 최대 5분). */
    private suspend fun listenLoop() {
        var wait = 2_000L
        try {
            while (true) {
                val acc = account
                val since = if (acc == null) null else withContext(Dispatchers.IO) { SyncState.parse(read("sync.json"), acc.uid).last }
                if (acc == null || since == null) { live = false; delay(5_000); continue }   // 로그인 전 · 첫 동기화 전
                val ok = runCatching { listenOnce(acc.uid, since) }.getOrDefault(false)
                live = false
                if (ok) { wait = 2_000L; continue }
                idToken = null                       // 키 문제일 수 있으니 다음엔 새 키로
                delay(wait)
                wait = (wait * 2).coerceAtMost(300_000L)
            }
        } finally { live = false }
    }

    private suspend fun listenOnce(uid: String, since: String): Boolean = coroutineScope {
        val s = LiveSession(PROJECT)
        val watcher = launch(Dispatchers.IO) { try { awaitCancellation() } finally { s.abort() } }   // 앱이 뒤로 가면 연결 끊기
        try {
            withContext(Dispatchers.IO) {
                val started = System.currentTimeMillis()
                s.run(token(), uid, since,
                    onLive = { live = true },
                    onChanged = { requestSync() },
                    stop = { account?.uid != uid || System.currentTimeMillis() - started > LIVE_RENEW })
            }
        } finally { watcher.cancel() }
    }

    suspend fun syncNow() = lock.withLock {
        val acc = account ?: return@withLock
        sync = Sync.Busy
        sync = try {
            val tok = withContext(Dispatchers.IO) { token() }
            val st = withContext(Dispatchers.IO) { SyncState.parse(read("sync.json"), acc.uid) }
            val since = st.last?.let { tsOf(it).minusSeconds(OVERLAP_S).toString() }
            val docs = withContext(Dispatchers.IO) { listOf("events", "lunar").flatMap { query(acc.uid, it, since, tok) } }
            // 받기 → 이 기기 일정에 반영(화면과 같은 스레드에서)
            val ev: MutableMap<String, Canon> = flatEvents(Store.events)
            val lun: MutableMap<String, Canon> = flatLunar(Store.lunar)
            if (applyRemote(docs, ev, lun, st)) Store.applyRemote(unflatEvents(ev), unflatLunar(lun))
            // 올리기: 바뀐 것만
            val writes = pendingWrites(ev, lun, st)
            withContext(Dispatchers.IO) {
                writes.chunked(400).forEach { commit(acc.uid, it, tok) }
                write("sync.json", st.toJson())
            }
            Sync.Ok(LocalTime.now().format(DateTimeFormatter.ofPattern("HH:mm")))
        } catch (e: CloudError) {
            Sync.Error(e.message ?: "동기화하지 못했어요")
        } catch (e: Exception) {
            Sync.Error("동기화하지 못했어요 (" + (e.message ?: e.javaClass.simpleName) + ")")
        }
    }

    private fun query(uid: String, col: String, since: String?, tok: String): List<RemoteDoc> {
        val q = JSONObject().put("from", JSONArray().put(JSONObject().put("collectionId", col)))
        if (since != null) {
            q.put("where", JSONObject().put("fieldFilter", JSONObject()
                .put("field", JSONObject().put("fieldPath", "updatedAt"))
                .put("op", "GREATER_THAN_OR_EQUAL")
                .put("value", JSONObject().put("timestampValue", since))))
        }
        val rows = JSONArray(http("POST", "$FS_URL/users/$uid:runQuery", JSONObject().put("structuredQuery", q).toString(), token = tok))
        return (0 until rows.length()).mapNotNull { i -> rows.optJSONObject(i)?.optJSONObject("document")?.let { remoteDoc(col, it) } }
    }

    private fun commit(uid: String, writes: List<Pair<String, Canon?>>, tok: String) {
        val arr = JSONArray()
        for ((key, c) in writes) {
            val col = key.substringBefore('|'); val id = key.substringAfter('|')
            val fields = JSONObject().put("id", fsEnc(id)).put("deleted", fsEnc(c == null))
            c?.forEach { (k, v) -> fields.put(k, fsEnc(v)) }
            arr.put(JSONObject()
                .put("update", JSONObject().put("name", "$FS_ROOT/users/$uid/$col/$id").put("fields", fields))
                .put("updateTransforms", JSONArray().put(JSONObject().put("fieldPath", "updatedAt").put("setToServerValue", "REQUEST_TIME"))))
        }
        http("POST", "$FS_URL:commit", JSONObject().put("writes", arr).toString(), token = tok)
    }
}
