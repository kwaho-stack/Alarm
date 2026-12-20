package com.gyeotduri.desk.data

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.gyeotduri.desk.core.CalData
import com.gyeotduri.desk.core.DEFAULT_MINUTE
import com.gyeotduri.desk.core.DayInfo
import com.gyeotduri.desk.core.Ev
import com.gyeotduri.desk.core.Holidays
import com.gyeotduri.desk.core.LunarEv
import com.gyeotduri.desk.core.LunarTable
import com.gyeotduri.desk.core.Memo
import com.gyeotduri.desk.core.memosFromJson
import com.gyeotduri.desk.core.memosToJson
import com.gyeotduri.desk.core.cleanEvent
import com.gyeotduri.desk.core.cleanLunar
import com.gyeotduri.desk.core.dayInfo
import com.gyeotduri.desk.core.eventsFromJson
import com.gyeotduri.desk.core.eventsToJson
import com.gyeotduri.desk.core.lunarFromJson
import com.gyeotduri.desk.core.lunarToJson
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate

/**
 * 앱 데이터(휴대폰 안 파일) — 데스크톱과 같은 모양의 events.json · lunar.json · config.json.
 * 화면은 이 값들을 읽어 바뀌면 자동으로 다시 그림(Compose state).
 */
object Store {
    private var dir: File? = null

    var events by mutableStateOf<Map<LocalDate, List<Ev>>>(emptyMap())
        private set
    var lunar by mutableStateOf<List<LunarEv>>(emptyList())
        private set
    /** 메모장(데스크톱과 같은 memos.json). */
    var memos by mutableStateOf<List<Memo>>(emptyList())
        private set
    var minute by mutableIntStateOf(DEFAULT_MINUTE)
        private set
    var enabled by mutableStateOf(true)
        private set
    /** 오늘만 직접 바꾼 평일(false)/휴일(true). */
    var override by mutableStateOf<Map<LocalDate, Boolean>>(emptyMap())
        private set

    var holidays: Holidays = Holidays(emptyMap())
        private set
    var table: LunarTable? = null
        private set

    val cal: CalData get() = CalData(events, lunar, table)

    /** 사용자가 일정을 고친 뒤 부름(클라우드 동기화 요청). */
    var onEdit: (() -> Unit)? = null
    /** 사용자가 메모를 고친 뒤 부름(쓰는 중에 계속 바뀌므로 클라우드엔 몰아서 올림). */
    var onMemoEdit: (() -> Unit)? = null
    /** 일정이 바뀐 뒤 부름(고침 · 동기화로 받음) — 홈 화면 위젯 다시 그리기. */
    var onChange: (() -> Unit)? = null

    fun info(day: LocalDate): DayInfo = dayInfo(day, holidays, override)

    @Synchronized
    fun init(ctx: Context) {
        if (dir != null) return
        val app = ctx.applicationContext
        load(app.filesDir) { name -> asset(app, name) }
    }

    /** 저장 폴더(d)와 앱에 넣은 표(asset)에서 불러오기. */
    @Synchronized
    fun load(d: File, asset: (String) -> String?) {
        holidays = Holidays.parse(asset("kr_holidays.json"))
        table = asset("lunar_months.json")?.let { runCatching { LunarTable.parse(it) }.getOrNull() }
        events = eventsFromJson(read(d, "events.json"))
        lunar = lunarFromJson(read(d, "lunar.json"))
        memos = memosFromJson(read(d, "memos.json"))
        val cfg = runCatching { JSONObject(read(d, "config.json") ?: "{}") }.getOrDefault(JSONObject())
        minute = cfg.optInt("minute", DEFAULT_MINUTE).coerceIn(0, 59)
        enabled = cfg.optBoolean("enabled", true)
        val today = LocalDate.now()
        val ov = cfg.optJSONObject("day_override")
        override = if (ov != null && ov.has(today.toString())) mapOf(today to ov.optBoolean(today.toString())) else emptyMap()
        dir = d
    }

    // ---------- 일정 ----------

    /** 일정 저장(새로 넣기·고치기). 같은 id 는 원래 자리에서 빼고 base 날에 넣음. */
    fun upsertEvent(base: LocalDate, ev: Ev): Boolean {
        val clean = cleanEvent(base, ev) ?: return false
        val m = events.mapValues { (_, l) -> l.filter { it.id != clean.id } }.toMutableMap()
        val list = (m[base] ?: emptyList()).toMutableList()
        val old = events[base]?.indexOfFirst { it.id == clean.id } ?: -1
        if (old in 0..list.size) list.add(old, clean) else list.add(clean)   // 고치면 원래 순서 그대로
        m[base] = list
        putEvents(m)
        return true
    }

    /** 끌어 옮기기: 그 일정 전체를 delta 일 뒤(앞)로. */
    fun moveEvent(id: String, delta: Long): Boolean {
        val (base, ev) = findEvent(id) ?: return false
        if (delta == 0L) return false
        val (nb, ne) = com.gyeotduri.desk.core.moveEvent(base, ev, delta)
        return upsertEvent(nb, ne)
    }

    /** 구글 캘린더에서 가져온 일정 넣기 → 새로 넣은 개수.
     *  이미 있는 일정(같은 gid · id)과 이 기기에서 전에 가져온 gid(가져온 뒤 지운 것)는 건너뜀. */
    fun addImported(items: List<Pair<LocalDate, Ev>>): Int {
        val d = dir ?: return 0
        val arr = runCatching { JSONObject(read(d, "gimport.json") ?: "{}").optJSONArray("done") }.getOrNull()
        val done = (0 until (arr?.length() ?: 0)).map { arr!!.optString(it) }.toMutableSet()
        val all = events.values.flatten()
        val have = all.map { it.gid }.filter { it.isNotEmpty() }.toMutableSet()
        val ids = all.map { it.id }.toMutableSet()
        val m = events.mapValues { (_, l) -> l.toMutableList() }.toMutableMap()
        var n = 0
        for ((base, ev) in items) {
            if (ev.gid in have || ev.gid in done || ev.id in ids) { done += ev.gid; continue }
            val c = cleanEvent(base, ev) ?: continue
            m.getOrPut(base) { mutableListOf() }.add(c)
            have += ev.gid; ids += c.id; done += ev.gid; n++
        }
        write("gimport.json", JSONObject().put("done", JSONArray(done.sorted())).toString())
        if (n > 0) putEvents(m)
        return n
    }

    fun deleteEvent(id: String) = putEvents(events.mapValues { (_, l) -> l.filter { it.id != id } })

    private fun putEvents(m: Map<LocalDate, List<Ev>>) {
        events = m.filterValues { it.isNotEmpty() }.toSortedMap()
        write("events.json", eventsToJson(events))
        onEdit?.invoke()
        onChange?.invoke()
    }

    /** 클라우드에서 받아 온 내용으로 바꾸기(다시 올리지 않음). */
    fun applyRemote(ev: Map<LocalDate, List<Ev>>, lun: List<LunarEv>) {
        events = ev.filterValues { it.isNotEmpty() }.toSortedMap()
        lunar = lun
        write("events.json", eventsToJson(events))
        write("lunar.json", lunarToJson(lunar))
        onChange?.invoke()
    }

    fun findEvent(id: String): Pair<LocalDate, Ev>? {
        for ((b, l) in events) l.firstOrNull { it.id == id }?.let { return b to it }
        return null
    }

    // ---------- 음력 일정 ----------

    fun upsertLunar(ev: LunarEv): Boolean {
        val clean = cleanLunar(ev) ?: return false
        val i = lunar.indexOfFirst { it.id == clean.id }
        lunar = if (i >= 0) lunar.toMutableList().also { it[i] = clean } else lunar + clean
        write("lunar.json", lunarToJson(lunar))
        onEdit?.invoke()
        onChange?.invoke()
        return true
    }

    fun deleteLunar(id: String) {
        lunar = lunar.filter { it.id != id }
        write("lunar.json", lunarToJson(lunar))
        onEdit?.invoke()
        onChange?.invoke()
    }

    // ---------- 메모장 ----------

    /** 메모 저장(새로 · 고침). 제목·본문이 다 비면 지움. */
    fun putMemo(m: Memo) {
        if (m.isEmpty) { deleteMemo(m.id); return }
        val i = memos.indexOfFirst { it.id == m.id }
        memos = if (i >= 0) memos.toMutableList().also { it[i] = m } else memos + m
        write("memos.json", memosToJson(memos))
        onMemoEdit?.invoke()
    }

    fun deleteMemo(id: String) {
        if (memos.none { it.id == id }) return
        memos = memos.filter { it.id != id }
        write("memos.json", memosToJson(memos))
        onMemoEdit?.invoke()
    }

    /** 클라우드에서 받아 온 메모로 바꾸기(다시 올리지 않음). */
    fun applyRemoteMemos(list: List<Memo>) {
        memos = list
        write("memos.json", memosToJson(memos))
    }

    // ---------- 매 시 기록 알림 · 평일/휴일 ----------

    fun changeMinute(v: Int) { minute = ((v % 60) + 60) % 60; saveConfig() }
    fun changeEnabled(v: Boolean) { enabled = v; saveConfig() }

    /** 오늘 평일 ↔ 휴일 바꾸기(원래 판단과 같아지면 지움). */
    fun swapToday() {
        val today = LocalDate.now()
        val now = info(today).holiday
        val raw = dayInfo(today, holidays).holiday
        override = if (!now == raw) emptyMap() else mapOf(today to !now)
        saveConfig()
    }

    private fun saveConfig() {
        val today = LocalDate.now()
        val o = JSONObject().put("minute", minute).put("enabled", enabled)
        val ov = JSONObject()
        override.filterKeys { it == today }.forEach { (k, v) -> ov.put(k.toString(), v) }
        o.put("day_override", ov)
        write("config.json", o.toString())
    }

    // ---------- 파일 ----------

    private fun asset(ctx: Context, name: String): String? =
        runCatching { ctx.assets.open(name).bufferedReader(Charsets.UTF_8).use { it.readText() } }.getOrNull()

    private fun read(d: File, name: String): String? =
        runCatching { File(d, name).takeIf { it.exists() }?.readText(Charsets.UTF_8) }.getOrNull()

    /** 다 쓴 뒤 바꿔치기(쓰다 꺼져도 파일이 깨지지 않게). */
    private fun write(name: String, text: String) {
        val d = dir ?: return
        runCatching {
            val tmp = File(d, "$name.tmp")
            tmp.writeText(text, Charsets.UTF_8)
            if (!tmp.renameTo(File(d, name))) {
                File(d, name).writeText(text, Charsets.UTF_8)
                tmp.delete()
            }
        }
    }
}
