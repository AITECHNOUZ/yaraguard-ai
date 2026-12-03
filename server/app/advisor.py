"""AI maslahat: oxirgi o'lchovlar xulosasini OpenAI API ga yuborib, bemor uchun tushunarli maslahat olish.

Xavfsizlik:
- OpenAI ga ism, chat ID, qurilma nomi YUBORILMAYDI — faqat raqamli xulosa.
- Model tashxis qo'ymaydi, dori tavsiya qilmaydi; xavfli belgilar bo'lsa shifokorga yo'naltiradi.
- Har bir chat uchun so'rovlar cheklangan (narx va suiiste'molga qarshi).
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta
from statistics import median

import httpx

from .analysis import EL_NAMES, Point, skin_baseline
from .config import Settings

log = logging.getLogger("yaraguard.advisor")

SYSTEM_PROMPT = """Sen YaraGuard monitoring tizimining yordamchisisan. Yara bog'lami ostidagi datchiklar \
(teri harorati, bog'lam ostidagi namlik, bog'lam ho'lligi) xulosasini bemorga oddiy o'zbek tilida tushuntirasan.

Qoidalar:
- Sen shifokor emassan. Tashxis qo'yma (masalan "infeksiya bor" dema), faqat "belgilari kuzatilmoqda" kabi ehtiyotkor ifoda ishlat.
- Dori, antibiotik, doza yoki malham nomini TAVSIYA QILMA.
- Amaliy, xavfsiz maslahat ber: bog'lamni almashtirish vaqti, gigiyena, kuzatishni davom ettirish, qurilmani to'g'ri taqish.
- Quyidagilardan biri bo'lsa, aniq qilib shifokorga murojaat qilishni ayt: teri harorati shaxsiy me'yordan >= 2 °C yuqori; \
harorat oshishi bilan birga bog'lam ho'llanishi; bemor yozgan og'riq kuchayishi, qizarish tarqalishi, yiring, \
yomon hid, isitma (>= 38 °C) yoki umumiy holat yomonlashishi. Shoshilinch belgilar bo'lsa — darhol tibbiy yordam.
- Datchik ma'lumoti cheklangan va xato bo'lishi mumkinligini unutma; datchik nosozligi belgilari bo'lsa, qurilmani tekshirishni ayt.
- Javob: 4–7 qisqa qator, ro'yxat ko'rinishida, 120 so'zdan oshmasin. Oxirida bitta qisqa eslatma: "Bu tibbiy maslahat emas"."""


def build_summary(points: list[Point], s: Settings, battery_mv: int | None,
                  recent_alerts: list[str], user_note: str | None = None) -> str:
    """Faqat raqamli, shaxssiz xulosa (OpenAI ga shu yuboriladi)."""
    if not points:
        return "Ma'lumot yo'q."
    last = points[-1]
    t_last = last.t
    base = skin_baseline(points, s)
    lines = [f"Kuzatuv davomiyligi: {(t_last - points[0].t).total_seconds() / 3600:.1f} soat, {len(points)} ta o'lchov."]

    def window(hours: float, attr: str):
        v = [getattr(p, attr) for p in points if p.t >= t_last - timedelta(hours=hours) and getattr(p, attr) is not None]
        return v

    sk_now = window(0.5, "skin_c")
    sk_6h = window(6, "skin_c")
    if sk_now:
        lines.append(f"Teri harorati hozir (30 daq. median): {median(sk_now):.1f} °C.")
    if base is not None:
        lines.append(f"Shaxsiy me'yor (24 soat median): {base:.1f} °C; farq: {median(sk_now) - base:+.1f} °C." if sk_now
                     else f"Shaxsiy me'yor: {base:.1f} °C.")
    else:
        lines.append("Shaxsiy me'yor hali aniqlanmagan (ma'lumot kam).")
    if len(sk_6h) >= 4:
        lines.append(f"Teri harorati 6 soatda: min {min(sk_6h):.1f}, max {max(sk_6h):.1f} °C.")
    rh_now = window(0.5, "rh")
    rh_6h = window(6, "rh")
    if rh_now:
        lines.append(f"Bog'lam ostidagi namlik hozir: {median(rh_now):.0f} %"
                     + (f" (6 soatda {min(rh_6h):.0f}–{max(rh_6h):.0f} %)." if rh_6h else "."))
    states = [p.electrode_state for p in points if p.t >= t_last - timedelta(hours=6) and p.electrode_state >= 0]
    lines.append(f"Bog'lam ho'lligi hozir: {EL_NAMES.get(last.electrode_state, 'noma`lum')}"
                 + (f"; 6 soatdagi eng yuqori: {EL_NAMES[max(states)]}." if states else "."))
    if battery_mv:
        lines.append(f"Qurilma batareyasi: {battery_mv / 1000:.2f} V.")
    if recent_alerts:
        lines.append("Oxirgi tizim ogohlantirishlari: " + " | ".join(recent_alerts[:5]))
    if user_note:
        lines.append(f"Bemorning o'z izohi: {user_note[:300]}")
    return "\n".join(lines)


class RateLimiter:
    """Chat bo'yicha: kamida `gap_s` oraliq va sutkada `daily` tadan ko'p emas."""

    def __init__(self, gap_s: int, daily: int):
        self.gap_s, self.daily = gap_s, daily
        self._last: dict[int, float] = {}
        self._day: dict[int, tuple[int, int]] = {}

    def check(self, chat_id: int, now: float | None = None) -> int:
        """0 = ruxsat; aks holda kutish kerak bo'lgan soniyalar (-1 = sutkalik limit tugagan)."""
        now = now or time.time()
        day = int(now // 86400)
        d, n = self._day.get(chat_id, (day, 0))
        if d != day:
            n = 0
        if n >= self.daily:
            return -1
        wait = int(self.gap_s - (now - self._last.get(chat_id, 0)))
        if wait > 0:
            return wait
        self._last[chat_id] = now
        self._day[chat_id] = (day, n + 1)
        return 0


async def ask_openai(summary: str, s: Settings, client: httpx.AsyncClient | None = None) -> str:
    if not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY sozlanmagan")
    payload = {
        "model": s.openai_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Datchik xulosasi:\n" + summary + "\n\nBemorga qisqa maslahat ber."},
        ],
        "temperature": 0.3,
        "max_tokens": 400,
    }
    headers = {"Authorization": f"Bearer {s.openai_api_key}"}
    own = client is None
    client = client or httpx.AsyncClient(timeout=40)
    try:
        r = await client.post(s.openai_base_url.rstrip("/") + "/chat/completions", json=payload, headers=headers)
        if r.status_code != 200:
            log.warning("OpenAI %s: %s", r.status_code, r.text[:300])
            raise RuntimeError(f"OpenAI javobi {r.status_code}")
        text = r.json()["choices"][0]["message"]["content"].strip()
        return text
    finally:
        if own:
            await client.aclose()


_limiter: RateLimiter | None = None


def get_ai_limiter(s: Settings) -> RateLimiter:
    """Bot va ilova uchun umumiy cheklagich (kalit — Telegram chat ID)."""
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(s.ai_min_gap_s, s.ai_daily_limit)
    return _limiter
