"""Bot tugmalari oqimi (Telegramsiz, soxta xabarlar bilan)."""
import asyncio
from types import SimpleNamespace as NS

from aiogram.filters import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app import bot as B
from app.db import create_device, get_sessionmaker, init_db

store = MemoryStorage()


def ctx(chat):
    return FSMContext(storage=store, key=StorageKey(bot_id=1, chat_id=chat, user_id=chat))


class Msg:
    def __init__(self, text="", chat=42):
        self.text, self.from_user, self.chat, self.out = text, NS(id=chat), NS(id=chat), []

    async def answer(self, t, **k):
        self.out.append(t)


async def _flow():
    await init_db()
    async with get_sessionmaker()() as s:
        dev, _ = await create_device(s, "Bot sinov")
    st = ctx(42)
    # tugma -> kod so'raladi
    m = Msg(B.B_LINK)
    await B.on_link_btn(m, st)
    assert await st.get_state() == B.Flow.link_code.state
    # noto'g'ri kod -> holat saqlanadi
    m = Msg("12")
    await B.on_link_code(m, st)
    assert await st.get_state() == B.Flow.link_code.state
    # to'g'ri kod (kichik harf, probel bilan) -> ulanadi
    code = dev.pair_code
    m = Msg(code[:3].lower() + " " + code[3:].lower())
    await B.on_link_code(m, st)
    assert "ulandi" in m.out[-1] and await st.get_state() is None
    # holat tugmasi
    m = Msg(B.B_STATUS)
    await B.on_status(m)
    assert "Bot sinov" in m.out[-1]
    # QR havola orqali boshqa chat
    m = Msg(chat=43)
    await B.on_start(m, CommandObject(prefix="/", command="start", args=code), ctx(43))
    assert "ulandi" in m.out[-1]
    # oddiy matn sifatida kod
    m = Msg(code, chat=44)
    await B.fallback(m)
    assert "ulandi" in m.out[-1]
    # admin emas
    m = Msg(B.B_ADD, chat=45)
    await B.on_add_btn(m, ctx(45))
    assert "faqat admin" in m.out[-1]


def test_button_flow():
    asyncio.run(_flow())


def test_main_keyboard_has_all_actions():
    texts = [b.text for row in B.main_kb(False).keyboard for b in row]
    for t in (B.B_STATUS, B.B_CHART, B.B_AI, B.B_ALERTS, B.B_EXPORT, B.B_LINK, B.B_SETTINGS, B.B_HELP):
        assert t in texts
    assert B.B_ADD not in texts and B.B_ADD in [b.text for row in B.main_kb(True).keyboard for b in row]


def test_qr_png():
    png = B.make_qr_png("https://t.me/x?start=ABCDEF", "ABCDEF")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 1000
