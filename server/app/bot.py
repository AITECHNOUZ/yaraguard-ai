"""Telegram bot (aiogram 3): bemor/shifokor uchun interfeys va ogohlantirishlar."""
from __future__ import annotations

import asyncio
import csv
import io
import logging
from datetime import timedelta, timezone

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BotCommand, BufferedInputFile, Message
from sqlalchemy import and_, delete, select

from .analysis import skin_baseline, status_text
from .charts import render_chart
from .config import get_settings
from .db import Alert, Device, Measurement, Subscriber, create_device, get_sessionmaker, utcnow
from .service import devices_of_chat, last_point, load_points, recent_alerts, subscribers_of

log = logging.getLogger("yaraguard.bot")
router = Router()

LEVEL_ICON = {1: "ℹ️", 2: "⚠️", 3: "🚨"}
DISCLAIMER = "YaraGuard — monitoring vositasi, tashxis qo'ymaydi. Shikoyat bo'lsa shifokorga murojaat qiling."

HELP = (
    "<b>YaraGuard AI</b> — yara bog'lami ostini kuzatish.\n\n"
    "/ulash KOD — qurilmani ulash (kod qurilma qutisida / admin beradi)\n"
    "/holat — oxirgi o'lchov\n"
    "/grafik [soat] — grafik (standart 24 soat)\n"
    "/ogohlantirishlar — oxirgi ogohlantirishlar\n"
    "/eksport [kun] — o'lchovlar CSV faylda (standart 7 kun)\n"
    "/uzish — qurilmani bu chatdan uzish\n\n"
    f"<i>{DISCLAIMER}</i>"
)


def _is_admin(m: Message) -> bool:
    return m.from_user is not None and m.from_user.id in get_settings().admins


def _loc(t, tz):
    return t.replace(tzinfo=timezone.utc).astimezone(tz)


@router.message(CommandStart())
@router.message(Command("yordam", "help"))
async def cmd_start(m: Message) -> None:
    await m.answer(HELP)


@router.message(Command("ulash"))
async def cmd_link(m: Message, command: CommandObject) -> None:
    code = (command.args or "").strip().upper().replace(" ", "")
    if not code:
        await m.answer("Kodni yozing: <code>/ulash ABC123</code>")
        return
    async with get_sessionmaker()() as s:
        dev = await s.scalar(select(Device).where(Device.pair_code == code))
        if dev is None:
            await m.answer("Bunday kod topilmadi. Kodni tekshirib qayta yuboring.")
            return
        exists = await s.scalar(select(Subscriber.id).where(
            and_(Subscriber.device_id == dev.id, Subscriber.chat_id == m.chat.id)))
        if not exists:
            s.add(Subscriber(device_id=dev.id, chat_id=m.chat.id))
            await s.commit()
    await m.answer(f"✅ <b>{dev.name}</b> ulandi. Ogohlantirishlar shu chatga keladi.\n/holat — oxirgi o'lchov")


@router.message(Command("uzish"))
async def cmd_unlink(m: Message) -> None:
    async with get_sessionmaker()() as s:
        res = await s.execute(delete(Subscriber).where(Subscriber.chat_id == m.chat.id))
        await s.commit()
    await m.answer("Qurilma uzildi." if res.rowcount else "Bu chatga ulangan qurilma yo'q.")


@router.message(Command("holat"))
async def cmd_status(m: Message) -> None:
    st = get_settings()
    async with get_sessionmaker()() as s:
        devs = await devices_of_chat(s, m.chat.id)
        if not devs:
            await m.answer("Avval qurilmani ulang: <code>/ulash KOD</code>")
            return
        for d in devs:
            pts = await load_points(s, d.id)
            last = pts[-1] if pts else await last_point(s, d.id)
            base = skin_baseline(pts, st) if pts else None
            txt = status_text(last, base, st.tz, d.battery_mv, d.last_seen, utcnow())
            seen = ""
            if d.last_seen and (utcnow() - d.last_seen) > timedelta(minutes=st.offline_after_min):
                seen = f"\n📡 Aloqa yo'q: oxirgi marta {_loc(d.last_seen, st.tz):%d.%m %H:%M}"
            await m.answer(f"<b>{d.name}</b>\n{txt}{seen}")


@router.message(Command("grafik"))
async def cmd_chart(m: Message, command: CommandObject) -> None:
    st = get_settings()
    try:
        hours = max(1, min(168, int((command.args or "24").strip())))
    except ValueError:
        hours = 24
    async with get_sessionmaker()() as s:
        devs = await devices_of_chat(s, m.chat.id)
        if not devs:
            await m.answer("Avval qurilmani ulang: <code>/ulash KOD</code>")
            return
        for d in devs:
            pts = await load_points(s, d.id, hours=max(hours, 26))
            base = skin_baseline(pts, st)
            if hours < 26 and pts:
                pts = [p for p in pts if p.t >= pts[-1].t - timedelta(hours=hours)]
            png = await asyncio.to_thread(render_chart, pts, st.tz, f"{d.name} — oxirgi {hours} soat", base)
            await m.answer_photo(BufferedInputFile(png, filename="grafik.png"),
                                 caption=f"{d.name}: {len(pts)} ta o'lchov")


@router.message(Command("ogohlantirishlar"))
async def cmd_alerts(m: Message) -> None:
    st = get_settings()
    async with get_sessionmaker()() as s:
        devs = await devices_of_chat(s, m.chat.id)
        if not devs:
            await m.answer("Avval qurilmani ulang: <code>/ulash KOD</code>")
            return
        for d in devs:
            al = await recent_alerts(s, d.id, 10)
            if not al:
                await m.answer(f"<b>{d.name}</b>: ogohlantirishlar yo'q.")
                continue
            lines = [f"{LEVEL_ICON.get(a.level, '')} {_loc(a.created_at, st.tz):%d.%m %H:%M} — {a.message}" for a in al]
            await m.answer(f"<b>{d.name}</b>\n" + "\n".join(lines))


@router.message(Command("eksport"))
async def cmd_export(m: Message, command: CommandObject) -> None:
    st = get_settings()
    try:
        days = max(1, min(90, int((command.args or "7").strip())))
    except ValueError:
        days = 7
    async with get_sessionmaker()() as s:
        devs = await devices_of_chat(s, m.chat.id)
        if not devs:
            await m.answer("Avval qurilmani ulang: <code>/ulash KOD</code>")
            return
        for d in devs:
            rows = await s.scalars(select(Measurement).where(and_(
                Measurement.device_id == d.id, Measurement.measured_at >= utcnow() - timedelta(days=days)))
                .order_by(Measurement.measured_at))
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["vaqt_mahalliy", "vaqt_utc", "teri_c", "havo_c", "namlik_pct", "elektrod_ohm", "elektrod_holat"])
            n = 0
            for r in rows:
                w.writerow([_loc(r.measured_at, st.tz).strftime("%Y-%m-%d %H:%M:%S"),
                            r.measured_at.strftime("%Y-%m-%d %H:%M:%S"), r.skin_c, r.air_c, r.rh,
                            r.electrode_ohm, r.electrode_state])
                n += 1
            data = buf.getvalue().encode("utf-8-sig")            # Excel uchun BOM
            await m.answer_document(BufferedInputFile(data, filename=f"yaraguard_{d.id}_{days}kun.csv"),
                                    caption=f"{d.name}: {n} ta o'lchov, {days} kun")


# ------------------------------ Admin ------------------------------
@router.message(Command("qurilma_qosh"))
async def cmd_add_device(m: Message, command: CommandObject) -> None:
    if not _is_admin(m):
        await m.answer("Bu buyruq faqat admin uchun.")
        return
    name = (command.args or "").strip() or "YaraGuard"
    async with get_sessionmaker()() as s:
        dev, token = await create_device(s, name)
    await m.answer(
        f"✅ Qurilma yaratildi: <b>{dev.name}</b> (id {dev.id})\n\n"
        f"Qurilma tokeni (sozlash portaliga kiriting, faqat bir marta ko'rsatiladi):\n<code>{token}</code>\n\n"
        f"Ulash kodi (bemor/shifokor botda yozadi):\n<code>/ulash {dev.pair_code}</code>")


@router.message(Command("qurilmalar"))
async def cmd_devices(m: Message) -> None:
    if not _is_admin(m):
        await m.answer("Bu buyruq faqat admin uchun.")
        return
    st = get_settings()
    async with get_sessionmaker()() as s:
        devs = list(await s.scalars(select(Device).order_by(Device.id)))
        lines = []
        for d in devs:
            subs = len(await subscribers_of(s, d.id))
            seen = _loc(d.last_seen, st.tz).strftime("%d.%m %H:%M") if d.last_seen else "—"
            lines.append(f"{d.id}. <b>{d.name}</b> kod <code>{d.pair_code}</code> | oxirgi: {seen} | "
                         f"FW {d.fw or '—'} | RSSI {d.rssi if d.rssi is not None else '—'} | obunachi {subs}")
    await m.answer("\n".join(lines) if lines else "Qurilmalar yo'q. /qurilma_qosh NOM")


@router.message(F.text)
async def fallback(m: Message) -> None:
    await m.answer("Buyruqni tanlang: /holat, /grafik, /yordam")


# ------------------------------ Yuborish ------------------------------
async def notify_alerts(bot: Bot, device_id: int, device_name: str, alerts: list[Alert]) -> None:
    if not alerts:
        return
    async with get_sessionmaker()() as s:
        chats = await subscribers_of(s, device_id)
    text = f"<b>{device_name}</b>\n" + "\n".join(f"{LEVEL_ICON.get(a.level, '')} {a.message}" for a in alerts)
    if any(a.level >= 2 for a in alerts):
        text += f"\n\n<i>{DISCLAIMER}</i>"
    for chat in chats:
        try:
            await bot.send_message(chat, text)
        except Exception as e:                       # bloklangan chat va h.k.
            log.warning("send_message %s: %s", chat, e)


async def offline_watchdog(bot: Bot, period_s: int = 300) -> None:
    """Qurilmadan uzoq vaqt ma'lumot kelmasa, bir marta xabar beradi."""
    st = get_settings()
    while True:
        try:
            limit = utcnow() - timedelta(minutes=st.offline_after_min)
            async with get_sessionmaker()() as s:
                devs = list(await s.scalars(select(Device).where(and_(
                    Device.last_seen.is_not(None), Device.last_seen < limit, Device.offline_notified == 0))))
                for d in devs:
                    d.offline_notified = 1
                    a = Alert(device_id=d.id, kind="aloqa", level=1,
                              message=f"Qurilmadan {st.offline_after_min} daqiqadan beri ma'lumot kelmayapti "
                                      f"(Wi-Fi, batareya yoki kalitni tekshiring).")
                    s.add(a)
                    await s.commit()
                    await notify_alerts(bot, d.id, d.name, [a])
        except Exception as e:
            log.exception("watchdog: %s", e)
        await asyncio.sleep(period_s)


BOT_COMMANDS = [
    BotCommand(command="holat", description="Oxirgi o'lchov"),
    BotCommand(command="grafik", description="Grafik (24 soat)"),
    BotCommand(command="ogohlantirishlar", description="Oxirgi ogohlantirishlar"),
    BotCommand(command="eksport", description="CSV eksport"),
    BotCommand(command="ulash", description="Qurilmani ulash: /ulash KOD"),
    BotCommand(command="uzish", description="Qurilmani uzish"),
    BotCommand(command="yordam", description="Yordam"),
]


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    return dp
