"""Mobil ilova uchun API (/api/app/*).

Kirish: botdagi "📱 Ilova" tugmasi 8 belgili bir martalik kod beradi (10 daqiqa) ->
ilova POST /api/app/login bilan kodni uzoq muddatli tokenga almashtiradi ->
keyingi so'rovlar "Authorization: Bearer <token>". Token Telegram chatiga bog'langan,
shuning uchun ilova o'sha chatga ulangan qurilmalarnigina ko'radi.
"""
from __future__ import annotations

import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from .advisor import ask_openai, build_summary, get_ai_limiter
from .analysis import EL_NAMES, skin_baseline
from .config import get_settings
from .db import (PAIR_ALPHABET, Alert, AppLoginCode, AppToken, Device, Measurement, get_sessionmaker,
                 hash_token, utcnow)
from .service import devices_of_chat, load_points

log = logging.getLogger("yaraguard.app")
router = APIRouter(prefix="/api/app", tags=["app"])

LOGIN_CODE_TTL_MIN = 10
DISCLAIMER = "YaraGuard — monitoring vositasi, tashxis qo'ymaydi. Shikoyat bo'lsa shifokorga murojaat qiling."


# ------------------------------ Yordamchi ------------------------------
def _iso(t) -> str | None:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def norm_login_code(text: str | None) -> str:
    return re.sub(r"[\s\-]", "", (text or "")).upper()


async def create_login_code(session: AsyncSession, chat_id: int) -> str:
    """Chat uchun yangi kod (eski/muddati o'tganlari o'chiriladi)."""
    now = utcnow()
    await session.execute(delete(AppLoginCode).where(
        (AppLoginCode.chat_id == chat_id) | (AppLoginCode.expires_at < now)))
    while True:
        code = "".join(secrets.choice(PAIR_ALPHABET) for _ in range(8))
        if not await session.scalar(select(AppLoginCode.id).where(AppLoginCode.code == code)):
            break
    session.add(AppLoginCode(code=code, chat_id=chat_id, expires_at=now + timedelta(minutes=LOGIN_CODE_TTL_MIN)))
    await session.commit()
    return code


async def revoke_app_tokens(session: AsyncSession, chat_id: int) -> int:
    res = await session.execute(delete(AppToken).where(AppToken.chat_id == chat_id))
    await session.commit()
    return res.rowcount or 0


async def get_session():
    async with get_sessionmaker()() as s:
        yield s


async def current_chat(authorization: str = Header(default=""),
                       session: AsyncSession = Depends(get_session)) -> int:
    token = authorization.removeprefix("Bearer ").strip()
    if len(token) < 20:
        raise HTTPException(401, "Kirish kerak")
    row = await session.scalar(select(AppToken).where(AppToken.token_hash == hash_token(token)))
    if row is None:
        raise HTTPException(401, "Sessiya tugagan. Botdan yangi kod oling.")
    now = utcnow()
    if row.last_used is None or now - row.last_used > timedelta(minutes=5):
        row.last_used = now
        await session.commit()
    return row.chat_id


async def _device_for(session: AsyncSession, chat_id: int, device_id: int) -> Device:
    for d in await devices_of_chat(session, chat_id):
        if d.id == device_id:
            return d
    raise HTTPException(404, "Qurilma topilmadi")


def _level_now(alerts: list[Alert], now) -> int:
    """So'nggi 60 daqiqadagi eng yuqori daraja (0 = hammasi joyida)."""
    lv = [a.level for a in alerts if a.created_at >= now - timedelta(minutes=60)]
    return max(lv) if lv else 0


# ------------------------------ Kirish ------------------------------
class LoginIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)


@router.post("/login")
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    code = norm_login_code(body.code)
    row = await session.scalar(select(AppLoginCode).where(AppLoginCode.code == code))
    if row is None or row.expires_at < utcnow():
        raise HTTPException(400, "Kod noto'g'ri yoki muddati tugagan. Botda '📱 Ilova' tugmasini qayta bosing.")
    token = secrets.token_urlsafe(32)
    session.add(AppToken(chat_id=row.chat_id, token_hash=hash_token(token), last_used=utcnow()))
    await session.delete(row)                       # bir martalik
    await session.commit()
    return {"token": token}


@router.post("/logout")
async def logout(authorization: str = Header(default=""), session: AsyncSession = Depends(get_session)):
    token = authorization.removeprefix("Bearer ").strip()
    await session.execute(delete(AppToken).where(AppToken.token_hash == hash_token(token)))
    await session.commit()
    return {"ok": True}


# ------------------------------ Ma'lumot ------------------------------
@router.get("/devices")
async def devices(chat_id: int = Depends(current_chat), session: AsyncSession = Depends(get_session)):
    st = get_settings()
    now = utcnow()
    out = []
    for d in await devices_of_chat(session, chat_id):
        pts = await load_points(session, d.id)
        last = pts[-1] if pts else None
        if last is None:
            m = await session.scalar(select(Measurement).where(Measurement.device_id == d.id)
                                     .order_by(desc(Measurement.measured_at)).limit(1))
            if m is not None:
                from .analysis import Point
                last = Point(m.measured_at, m.skin_c, m.air_c, m.rh, m.electrode_ohm, m.electrode_state)
        al = list(await session.scalars(select(Alert).where(Alert.device_id == d.id)
                                        .order_by(desc(Alert.created_at)).limit(20)))
        online = bool(d.last_seen and now - d.last_seen <= timedelta(minutes=st.offline_after_min))
        out.append({
            "id": d.id, "name": d.name, "online": online, "last_seen": _iso(d.last_seen),
            "battery_mv": d.battery_mv, "rssi": d.rssi, "fw": d.fw,
            "level": _level_now(al, now),
            "baseline_c": round(b, 2) if (b := skin_baseline(pts, st)) is not None else None,
            "last": None if last is None else {
                "t": _iso(last.t), "skin_c": last.skin_c, "air_c": last.air_c, "rh": last.rh,
                "electrode_ohm": last.electrode_ohm, "electrode_state": last.electrode_state,
                "electrode_name": EL_NAMES.get(last.electrode_state, "noma'lum")},
            "alert": None if not al else {"level": al[0].level, "message": al[0].message, "t": _iso(al[0].created_at)},
        })
    return {"devices": out, "server_time": _iso(now), "disclaimer": DISCLAIMER}


@router.get("/devices/{device_id}/history")
async def history(device_id: int, hours: int = Query(24, ge=1, le=168),
                  chat_id: int = Depends(current_chat), session: AsyncSession = Depends(get_session)):
    await _device_for(session, chat_id, device_id)
    since = utcnow() - timedelta(hours=hours)
    rows = await session.scalars(select(Measurement).where(and_(
        Measurement.device_id == device_id, Measurement.measured_at >= since)).order_by(Measurement.measured_at))
    rows = list(rows)
    step = max(1, len(rows) // 600)                 # telefon uchun yetarli: <= ~600 nuqta
    pts = [{"t": _iso(m.measured_at), "skin": m.skin_c, "air": m.air_c, "rh": m.rh, "el": m.electrode_state}
           for m in rows[::step]]
    return {"hours": hours, "points": pts}


@router.get("/devices/{device_id}/alerts")
async def alerts(device_id: int, limit: int = Query(30, ge=1, le=100),
                 chat_id: int = Depends(current_chat), session: AsyncSession = Depends(get_session)):
    await _device_for(session, chat_id, device_id)
    rows = await session.scalars(select(Alert).where(Alert.device_id == device_id)
                                 .order_by(desc(Alert.created_at)).limit(limit))
    return {"alerts": [{"id": a.id, "kind": a.kind, "level": a.level, "message": a.message,
                        "t": _iso(a.created_at)} for a in rows]}


class AdviceIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)


@router.post("/devices/{device_id}/advice")
async def advice(device_id: int, body: AdviceIn, chat_id: int = Depends(current_chat),
                 session: AsyncSession = Depends(get_session)):
    st = get_settings()
    if not st.openai_api_key:
        raise HTTPException(503, "AI maslahat serverda sozlanmagan.")
    d = await _device_for(session, chat_id, device_id)
    pts = await load_points(session, d.id)
    if not pts:
        raise HTTPException(409, "Oxirgi 26 soatda ma'lumot yo'q, maslahat berib bo'lmaydi.")
    wait = get_ai_limiter(st).check(chat_id)
    if wait == -1:
        raise HTTPException(429, "Bugungi AI maslahatlar limiti tugadi.")
    if wait > 0:
        raise HTTPException(429, f"Iltimos, {wait} soniyadan keyin qayta so'rang.")
    al = [a.message for a in await session.scalars(
        select(Alert).where(and_(Alert.device_id == d.id, Alert.created_at >= utcnow() - timedelta(hours=24)))
        .order_by(desc(Alert.created_at)).limit(5))]
    try:
        text = await ask_openai(build_summary(pts, st, d.battery_mv, al, body.note), st)
    except Exception as e:
        log.warning("AI (ilova): %s", e)
        raise HTTPException(502, "AI xizmatiga ulanib bo'lmadi. Birozdan keyin urinib ko'ring.")
    return {"text": text, "disclaimer": DISCLAIMER}
