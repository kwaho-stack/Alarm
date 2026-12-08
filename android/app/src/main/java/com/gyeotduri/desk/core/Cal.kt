package com.gyeotduri.desk.core

import org.json.JSONObject
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit

// 데스크톱 app.js · scheduler.py 의 캘린더 규칙을 그대로 옮김

/** 일요일 = 0 … 토요일 = 6 (자바스크립트 getDay 와 같음). */
val LocalDate.dow: Int get() = dayOfWeek.value % 7

val DAYS_KO = listOf("일", "월", "화", "수", "목", "금", "토")

/** 기간 일정 길이(일). 끝날이 없으면 1. */
fun spanLen(base: LocalDate, ev: Ev): Int {
    val end = parseDate(ev.end) ?: return 1
    if (end <= base) return 1
    return minOf(MAX_SPAN_DAYS, ChronoUnit.DAYS.between(base, end).toInt() + 1)
}

/** 일정을 delta 일만큼 옮기기(데스크톱 끌어 옮기기와 같음): 시작일 · 끝날 · 매주 요일을 함께 밈. */
fun moveEvent(base: LocalDate, ev: Ev, delta: Long): Pair<LocalDate, Ev> {
    val nb = base.plusDays(delta)
    val end = parseDate(ev.end)?.plusDays(delta)?.toString() ?: ev.end
    val days = if (ev.repeat == "weekly" && ev.days.isNotEmpty()) ev.days.map { (((it + delta) % 7 + 7) % 7).toInt() }.sorted() else ev.days
    return nb to ev.copy(end = end, days = days)
}

/** 반복 규칙상 s 날에 시작하는지(s >= 시작일). */
fun startsOn(base: LocalDate, ev: Ev, s: LocalDate): Boolean = when (ev.repeat) {
    "" -> s == base
    "weekly" -> (ev.days.ifEmpty { listOf(base.dow) }).contains(s.dow)
    "monthly" -> s.dayOfMonth == base.dayOfMonth
    "yearly" -> s.dayOfMonth == base.dayOfMonth && s.monthValue == base.monthValue
    else -> false
}

/** 그날(key)이 걸리는 회차의 시작일(없으면 null). */
fun occStart(base: LocalDate, ev: Ev, key: LocalDate): LocalDate? {
    if (key < base) return null
    val len = spanLen(base, ev)
    for (o in 0 until len) {
        val s = key.minusDays(o.toLong())
        if (s < base) break
        if (startsOn(base, ev, s)) return s
    }
    return null
}

/** 그날 보이는 일정 한 회차. base = 원래 시작일(음력 일정은 null). */
data class Occ(val base: LocalDate?, val ev: Ev?, val lun: LunarEv?, val start: LocalDate, val end: LocalDate) {
    val id: String get() = ev?.id ?: lun!!.id
    val title: String get() = ev?.title ?: lun!!.title
    val color: String get() = ev?.color ?: lun!!.color
    val time: String get() = ev?.time ?: ""
    val isLunar: Boolean get() = lun != null
    /** 같은 회차를 가리키는 키(여러 칸에 이어진 막대를 한 조각으로). */
    val sid: String get() = (base?.toString() ?: "lunar") + "|" + id + "|" + start
}

class CalData(
    val events: Map<LocalDate, List<Ev>>,
    val lunar: List<LunarEv>,
    val lunarTable: LunarTable?,
) {
    /** 그날 보이는 일정(기간·반복·음력 포함) — 하루 종일 먼저(먼저 넣은 게 위), 그다음 시간순. */
    fun occ(key: LocalDate): List<Occ> {
        val out = mutableListOf<Occ>()
        for ((b, list) in events) {
            if (b > key) continue
            for (ev in list) {
                val s = occStart(b, ev, key) ?: continue
                out += Occ(b, ev, null, s, s.plusDays(spanLen(b, ev) - 1L))
            }
        }
        val t = lunarTable
        if (t != null) for (ev in lunar) if (t.hits(ev, key)) out += Occ(null, null, ev, key, key)
        return out.sortedWith(compareBy<Occ> { it.time }.thenBy { made(it.id) })
    }
}

// ---------- 음력(한국 음력 표: assets/lunar_months.json) ----------

data class LunarDate(val y: Int, val m: Int, val leap: Boolean, val d: Int)

class LunarTable(private val starts: LongArray, private val ys: IntArray, private val ms: IntArray, private val leaps: BooleanArray) {
    fun lunarOf(day: LocalDate): LunarDate? {
        val e = day.toEpochDay()
        if (starts.isEmpty() || e < starts[0]) return null
        var lo = 0
        var hi = starts.size - 1
        while (lo < hi) {   // e 이하인 마지막 달 시작
            val mid = (lo + hi + 1) / 2
            if (starts[mid] <= e) lo = mid else hi = mid - 1
        }
        if (lo == starts.size - 1 && e - starts[lo] > 30) return null   // 표 끝 너머
        return LunarDate(ys[lo], ms[lo], leaps[lo], (e - starts[lo]).toInt() + 1)
    }

    /** 그 양력 날이 음력 일정 날인지(윤달은 빼고, 30일이 없는 달은 29일에). */
    fun hits(ev: LunarEv, key: LocalDate): Boolean {
        val l = lunarOf(key) ?: return false
        if (l.leap || l.m != ev.lm) return false
        if (!ev.yearly && l.y != ev.ly) return false
        if (l.d == ev.ld) return true
        return ev.ld == 30 && l.d == 29 && lunarOf(key.plusDays(1))?.d == 1
    }

    /** 음력 y년 m월 d일 → 양력(없으면 null). */
    fun solar(y: Int, m: Int, d: Int): LocalDate? {
        var k = LocalDate.of(y, m, 1)
        repeat(90) {
            if (hits(LunarEv("", "x", "", m, d, false, y), k)) return k
            k = k.plusDays(1)
        }
        return null
    }

    /** 오늘부터 처음 오는 그 음력 날(양력 + 음력 해). */
    fun next(m: Int, d: Int, today: LocalDate): Pair<LocalDate, Int>? {
        val y0 = lunarOf(today)?.y ?: today.year
        for (y in y0 - 1..y0 + 2) {
            val k = solar(y, m, d)
            if (k != null && k >= today) return k to y
        }
        return null
    }

    companion object {
        fun parse(text: String): LunarTable {
            val arr = JSONObject(text).getJSONArray("months")
            val n = arr.length()
            val st = LongArray(n)
            val y = IntArray(n)
            val m = IntArray(n)
            val lp = BooleanArray(n)
            for (i in 0 until n) {
                val a = arr.getJSONArray(i)
                st[i] = LocalDate.parse(a.getString(0)).toEpochDay()
                y[i] = a.getInt(1); m[i] = a.getInt(2); lp[i] = a.getInt(3) == 1
            }
            return LunarTable(st, y, m, lp)
        }
    }
}

// ---------- 공휴일 · 평일/휴일 ----------

/** 공무원은 노동절(근로자의 날)에 출근 → 휴일로 보지 않음(데스크톱 scheduler._NOT_OFF 와 같음). */
private val NOT_OFF = listOf("노동절", "근로자")

/** 화면용 짧은 이름(데스크톱 scheduler.short_holiday 와 같음): 기독탄신일→성탄절, 신정연휴→신정,
 *  설날·추석 전날/다음날→설날·추석 연휴, ○○ 대체 휴일→대체공휴일. */
fun shortHoliday(name: String): String {
    val out = mutableListOf<String>()
    for (raw in name.split(";")) {
        var part = raw.trim()
        if (part.isEmpty()) continue
        part = when {
            "대체 휴일" in part || "대체휴일" in part -> "대체공휴일"
            part == "설날 전날" || part == "설날 다음날" -> "설날 연휴"
            part == "추석 전날" || part == "추석 다음날" -> "추석 연휴"
            part == "기독탄신일" -> "성탄절"
            part == "신정연휴" -> "신정"
            else -> part
        }
        if (part !in out) out += part
    }
    return out.joinToString("; ")
}

class Holidays(private val names: Map<LocalDate, String>) {
    /** 칸에 쓰는 이름(여러 개면 첫 번째) — 윈도우 프로그램 캘린더와 같은 짧은 이름. 노동절은 휴일 아님. */
    fun name(day: LocalDate): String? {
        val n = names[day] ?: return null
        if (NOT_OFF.any { it in n }) return null
        return shortHoliday(n).split(";").first().trim().ifEmpty { null }
    }

    companion object {
        fun parse(text: String?): Holidays {
            val o = runCatching { JSONObject(text ?: "{}").optJSONObject("holidays") }.getOrNull() ?: return Holidays(emptyMap())
            val m = HashMap<LocalDate, String>()
            for (k in o.keys()) parseDate(k)?.let { m[it] = o.optString(k) }
            return Holidays(m)
        }
    }
}

data class DayInfo(val holiday: Boolean, val reason: String?, val manual: Boolean = false)

/** override: 오늘 직접 바꾼 평일(false)/휴일(true). */
fun dayInfo(day: LocalDate, hol: Holidays, override: Map<LocalDate, Boolean> = emptyMap()): DayInfo {
    override[day]?.let { return DayInfo(it, null, true) }
    hol.name(day)?.let { return DayInfo(true, it) }
    if (day.dow == 6) return DayInfo(true, "토요일")
    if (day.dow == 0) return DayInfo(true, "일요일")
    return DayInfo(false, null)
}

// ---------- 매 시 기록 알림(데스크톱 scheduler 와 같은 시각) ----------

val WEEKDAY_HOURS = (0..8).toList() + (18..23).toList()   // 평일: 저녁 6시 ~ 아침 8시
val HOLIDAY_HOURS = (0..23).toList()                       // 휴일: 매 시각
const val DEFAULT_MINUTE = 5

fun slotsOn(day: LocalDate, minute: Int, info: (LocalDate) -> DayInfo): List<LocalDateTime> {
    val hours = if (info(day).holiday) HOLIDAY_HOURS else WEEKDAY_HOURS
    return hours.map { day.atTime(it, minute) }
}

fun nextSlot(minute: Int, now: LocalDateTime, info: (LocalDate) -> DayInfo): LocalDateTime? {
    for (i in 0..2) {
        val day = now.toLocalDate().plusDays(i.toLong())
        slotsOn(day, minute, info).firstOrNull { it > now }?.let { return it }
    }
    return null
}

/** "오늘 15:05" · "내일 00:05" · "수요일 00:05" */
fun slotText(at: LocalDateTime, now: LocalDateTime): String {
    val d = ChronoUnit.DAYS.between(now.toLocalDate(), at.toLocalDate())
    val day = when (d) { 0L -> "오늘"; 1L -> "내일"; else -> DAYS_KO[at.toLocalDate().dow] + "요일" }
    return "%s %02d:%02d".format(day, at.hour, at.minute)
}

// ---------- 초과근무 가능 시간 ----------

const val OT_HOURS_PER_DAY = 4

fun is2nd4thFriday(day: LocalDate) = day.dow == 5 && (day.dayOfMonth in 8..14 || day.dayOfMonth in 22..28)

data class OtCapacity(val days: Int, val excluded: Int, val usable: Int, val hours: Int, val month: Int, val lastDay: Int)

/** 오늘(포함)부터 월말까지 남은 날 − 둘째·넷째 금요일, × 4시간. */
fun otCapacity(today: LocalDate): OtCapacity {
    val last = today.withDayOfMonth(today.lengthOfMonth())
    val days = ChronoUnit.DAYS.between(today, last).toInt() + 1
    val excluded = (0 until days).count { is2nd4thFriday(today.plusDays(it.toLong())) }
    val usable = days - excluded
    return OtCapacity(days, excluded, usable, usable * OT_HOURS_PER_DAY, today.monthValue, last.dayOfMonth)
}

// ---------- 목록에 쓰는 글 ----------

fun beforeText(b: Int) = when (b) { 0 -> "정시"; 60 -> "1시간 전"; else -> "${b}분 전" }

/** 반복·기간 설명: "매주 월·수" · "매월 7일" · "매년 12월 7일" · "12월 8일 ~ 10일" · "" */
fun ruleText(base: LocalDate, ev: Ev, start: LocalDate = base): String {
    if (ev.end.isNotEmpty()) {
        val e = start.plusDays(spanLen(base, ev) - 1L)
        val tail = if (e.monthValue == start.monthValue) "${e.dayOfMonth}일" else "${e.monthValue}월 ${e.dayOfMonth}일"
        return "${start.monthValue}월 ${start.dayOfMonth}일 ~ $tail"
    }
    return when (ev.repeat) {
        "weekly" -> "매주 " + ev.days.ifEmpty { listOf(base.dow) }.sortedBy { (it + 6) % 7 }.joinToString("·") { DAYS_KO[it] }
        "monthly" -> "매월 ${base.dayOfMonth}일"
        "yearly" -> "매년 ${base.monthValue}월 ${base.dayOfMonth}일"
        else -> ""
    }
}
