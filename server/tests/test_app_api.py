from fastapi.testclient import TestClient

from app.appapi import create_login_code
from app.db import Subscriber, create_device, get_sessionmaker
from app.main import app
from tools.simulate_device import make_readings

CHAT = 555001


async def _setup(name: str, chat: int):
    async with get_sessionmaker()() as s:
        dev, token = await create_device(s, name)
        s.add(Subscriber(device_id=dev.id, chat_id=chat))
        await s.commit()
        code = await create_login_code(s, chat)
    return dev, token, code


async def _code(chat: int):
    async with get_sessionmaker()() as s:
        return await create_login_code(s, chat)


def test_app_login_and_data():
    with TestClient(app) as c:
        dev, token, code = c.portal.call(_setup, "Ilova bemor", CHAT)
        data = make_readings(26, 300, "normal")
        assert c.post("/api/measure", json={"readings": data},
                      headers={"Authorization": f"Bearer {token}"}).status_code == 200

        assert c.get("/api/app/devices").status_code == 401
        assert c.post("/api/app/login", json={"code": "ZZZZ-ZZZZ"}).status_code == 400

        r = c.post("/api/app/login", json={"code": f"{code[:4]}-{code[4:].lower()}"})
        assert r.status_code == 200
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        # kod bir martalik
        assert c.post("/api/app/login", json={"code": code}).status_code == 400

        js = c.get("/api/app/devices", headers=h).json()
        assert [d["id"] for d in js["devices"]] == [dev.id]
        d = js["devices"][0]
        assert d["online"] and d["last"]["skin_c"] is not None and d["level"] == 0

        hist = c.get(f"/api/app/devices/{dev.id}/history?hours=24", headers=h).json()
        assert 250 < len(hist["points"]) <= 600 and set(hist["points"][0]) == {"t", "skin", "air", "rh", "el"}
        assert c.get(f"/api/app/devices/{dev.id}/alerts", headers=h).json() == {"alerts": []}

        # AI kaliti yo'q -> 503
        assert c.post(f"/api/app/devices/{dev.id}/advice", json={}, headers=h).status_code == 503

        # CORS (Capacitor WebView)
        pre = c.options("/api/app/devices", headers={"Origin": "https://localhost",
                                                      "Access-Control-Request-Method": "GET",
                                                      "Access-Control-Request-Headers": "authorization"})
        assert pre.status_code == 200

        assert c.post("/api/app/logout", headers=h).json() == {"ok": True}
        assert c.get("/api/app/devices", headers=h).status_code == 401


def test_app_other_chat_cannot_see_device():
    with TestClient(app) as c:
        dev, _, _ = c.portal.call(_setup, "Begona", 555002)
        code = c.portal.call(_code, 555003)
        h = {"Authorization": "Bearer " + c.post("/api/app/login", json={"code": code}).json()["token"]}
        assert c.get("/api/app/devices", headers=h).json()["devices"] == []
        assert c.get(f"/api/app/devices/{dev.id}/history", headers=h).status_code == 404


def test_webapp_served():
    with TestClient(app) as c:
        r = c.get("/app/")
        assert r.status_code == 200 and "YaraGuard" in r.text and "manifest.webmanifest" in r.text
        m = c.get("/app/manifest.webmanifest").json()
        assert m["start_url"] == "/app/" and any(i["purpose"] == "maskable" for i in m["icons"])
        assert c.get("/app/sw.js").status_code == 200
        assert c.get("/app/icon-512.png").headers["content-type"] == "image/png"


def test_assetlinks():
    with TestClient(app) as c:
        js = c.get("/.well-known/assetlinks.json").json()
        assert js[0]["target"]["package_name"] == "uz.yaraguard.app"
