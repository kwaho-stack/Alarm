package com.gyeotduri.desk.data

import android.app.Activity
import android.content.Intent
import android.content.IntentSender
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.google.android.gms.auth.api.identity.AuthorizationRequest
import com.google.android.gms.auth.api.identity.AuthorizationResult
import com.google.android.gms.auth.api.identity.Identity
import com.google.android.gms.common.api.ApiException
import com.google.android.gms.common.api.CommonStatusCodes
import com.google.android.gms.common.api.Scope
import com.gyeotduri.desk.core.GImport
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.Instant
import java.time.temporal.ChronoUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * 구글 캘린더 일정 가져오기(누를 때 한 번 복사하고 끝 — 연결 정보는 앱에 남기지 않음).
 * 구글 허락(처음이면 허락 창) → 기본 캘린더의 1년 전부터 앞으로 일정을 읽어 곁두리 일정으로 넣음
 * → 계정 동기화로 PC · 웹에도. 변환 규칙은 core/GImport(PC · 웹과 같음).
 */
object GImporter {
    sealed interface St {
        data object Idle : St
        data object Wait : St
        data object Busy : St
        data class Done(val n: Int) : St
        data class Error(val msg: String) : St
    }

    var state by mutableStateOf<St>(St.Idle)
        private set

    private const val PAST_DAYS = 365L
    private const val AHEAD_DAYS = 365L
    private const val MAX_INSTANCES = 400

    /** 가져오기 버튼: 허락 창이 필요하면 launch 로 띄우고(결과는 onResult), 이미 허락했으면 바로 가져옴. */
    suspend fun start(act: Activity, launch: (IntentSender) -> Unit) {
        if (state == St.Busy) return   // 허락 창이 사라졌을 수도 있으니 기다리는 중엔 다시 눌러도 됨
        state = St.Wait
        val res = try {
            authorize(act)
        } catch (e: Exception) {
            state = St.Error("구글 허락을 받지 못했어요 (" + ((e as? ApiException)?.statusCode ?: e.javaClass.simpleName) + ")")
            return
        }
        val pi = res.pendingIntent
        if (res.hasResolution() && pi != null) {
            try { launch(pi.intentSender) } catch (e: Exception) { state = St.Error("구글 허락 창을 열지 못했어요") }
            return
        }
        run(res.accessToken)
    }

    /** 허락 창에서 돌아옴. */
    suspend fun onResult(act: Activity, ok: Boolean, data: Intent?) {
        if (!ok || data == null) { state = St.Idle; return }
        val res = try {
            Identity.getAuthorizationClient(act).getAuthorizationResultFromIntent(data)
        } catch (e: ApiException) {
            state = if (e.statusCode == CommonStatusCodes.CANCELED) St.Idle else St.Error("구글 허락을 받지 못했어요 (${e.statusCode})")
            return
        }
        run(res.accessToken)
    }

    private suspend fun authorize(act: Activity): AuthorizationResult = suspendCancellableCoroutine { c ->
        val req = AuthorizationRequest.builder().setRequestedScopes(listOf(Scope(GImport.SCOPE))).build()
        Identity.getAuthorizationClient(act).authorize(req)
            .addOnSuccessListener { c.resume(it) }
            .addOnFailureListener { c.resumeWithException(it) }
    }

    private suspend fun run(token: String?) {
        if (token.isNullOrEmpty()) { state = St.Error("구글 허락을 받지 못했어요"); return }
        state = St.Busy
        state = try {
            val items = withContext(Dispatchers.IO) { collect(token) }
            St.Done(Store.addImported(items.map { it.base to it.ev }))
        } catch (e: IOException) {
            St.Error(e.message ?: "인터넷 연결을 확인해 주세요")
        } catch (e: Exception) {
            St.Error("가져오지 못했어요 (" + (e.message ?: e.javaClass.simpleName) + ")")
        }
    }

    // ---------- 읽기 ----------

    private fun get(url: String, token: String): JSONObject {
        val c = (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = 20_000; readTimeout = 30_000; useCaches = false
            setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            val code = try { c.responseCode } catch (e: IOException) { throw IOException("인터넷 연결을 확인해 주세요") }
            if (code == 403) throw IOException("캘린더 권한에 체크하고 다시 해 주세요")
            if (code !in 200..299) throw IOException("구글 캘린더를 읽지 못했어요 ($code)")
            return JSONObject(c.inputStream.bufferedReader().use { it.readText() })
        } finally {
            c.disconnect()
        }
    }

    private fun getAll(url: String, q: Map<String, String>, token: String): List<JSONObject> {
        val out = mutableListOf<JSONObject>()
        var page: String? = null
        do {
            val qs = (q + (page?.let { mapOf("pageToken" to it) } ?: emptyMap()))
                .entries.joinToString("&") { (k, v) -> k + "=" + URLEncoder.encode(v, "UTF-8") }
            val r = get("$url?$qs", token)
            val items = r.optJSONArray("items")
            for (i in 0 until (items?.length() ?: 0)) items!!.optJSONObject(i)?.let { out += it }
            page = r.optString("nextPageToken").takeIf { it.isNotEmpty() }
        } while (page != null)
        return out
    }

    private fun collect(token: String): List<GImport.Item> {
        val now = Instant.now().truncatedTo(ChronoUnit.SECONDS)
        val tMin = now.minus(PAST_DAYS, ChronoUnit.DAYS).toString()
        val tMax = now.plus(AHEAD_DAYS, ChronoUnit.DAYS).toString()
        val out = mutableListOf<GImport.Item>()
        for (g in getAll(GImport.API, mapOf("timeMin" to tMin, "maxResults" to "250", "singleEvents" to "false"), token)) {
            val gid = g.optString("id")
            if (gid.isEmpty() || g.optString("status") == "cancelled" || g.optString("recurringEventId").isNotEmpty() ||
                GImport.oldCopy(gid)) continue   // 반복의 한 회차만 바꾼 것 · 예전 연동이 올린 복사본은 건너뜀
            val it = GImport.fromGoogle(g) ?: continue
            if (it.ok) { out += it; continue }
            // 곁두리 반복으로 못 옮김 → 회차마다 따로
            val inst = getAll(GImport.API + "/" + URLEncoder.encode(gid, "UTF-8") + "/instances",
                mapOf("timeMin" to tMin, "timeMax" to tMax, "maxResults" to "250"), token)
            for (i in inst.take(MAX_INSTANCES)) {
                if (i.optString("status") == "cancelled" || i.optString("id").isEmpty()) continue
                GImport.fromGoogle(i, withRule = false)?.let { out += it }
            }
        }
        return out
    }
}
