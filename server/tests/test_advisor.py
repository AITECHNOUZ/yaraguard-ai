import asyncio
import json
from datetime import datetime, timedelta

import httpx

from app.advisor import SYSTEM_PROMPT, RateLimiter, ask_openai, build_summary
from app.analysis import Point
from app.config import Settings

S = Settings(bot_token="", database_url="sqlite+aiosqlite://", openai_api_key="sk-test", openai_model="test-model")
T0 = datetime(2026, 12, 1)


def pts():
    p = [Point(T0 + timedelta(minutes=5 * i), 33.5, 31.5, 85.0, None, 0) for i in range(300)]
    for x in p[-6:]:
        x.skin_c, x.electrode_state, x.electrode_ohm = 35.8, 2, 60000
    return p


def test_summary_is_numeric_and_anonymous():
    s = build_summary(pts(), S, 3900, ["Bog'lam ho'llandi."], "og'riq kuchaydi")
    assert "35.8" in s and "+2.3" in s and "33.5" in s
    assert "ho'l" in s and "3.90 V" in s and "og'riq kuchaydi" in s
    assert "Bemorning o'z izohi" in s           # qurilma nomi/ism funksiyaga umuman berilmaydi
    assert build_summary([], S, None, []) == "Ma'lumot yo'q."


def test_rate_limiter():
    rl = RateLimiter(gap_s=120, daily=2)
    assert rl.check(1, now=1000) == 0
    assert rl.check(1, now=1050) == 70            # 120 s kutish kerak
    assert rl.check(2, now=1050) == 0             # boshqa chat mustaqil
    assert rl.check(1, now=1200) == 0
    assert rl.check(1, now=1400) == -1            # sutkalik limit
    assert rl.check(1, now=1000 + 86400) == 0     # ertasi kun


def test_ask_openai_request_and_reply():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["authorization"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "- Bog'lamni almashtiring\n- Bu tibbiy maslahat emas"}}]})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await ask_openai("xulosa", S, client=c)

    out = asyncio.run(go())
    assert out.startswith("- Bog'lamni")
    assert seen["url"].endswith("/v1/chat/completions") and seen["auth"] == "Bearer sk-test"
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["messages"][0]["content"] == SYSTEM_PROMPT


def test_ask_openai_error():
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={}))) as c:
            try:
                await ask_openai("x", S, client=c)
            except RuntimeError as e:
                return str(e)
    assert "401" in asyncio.run(go())
