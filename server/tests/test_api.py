from fastapi.testclient import TestClient

from app.db import create_device, get_sessionmaker
from app.main import app
from tools.simulate_device import make_readings


def test_full_flow():
    with TestClient(app) as c:
        assert c.get("/health").json() == {"ok": True}
        dev, token = c.portal.call(_create, "Bemor 1")
        assert len(token) >= 30 and len(dev.pair_code) == 6

        # noto'g'ri token
        r = c.post("/api/measure", json={"readings": [{"age_s": 0, "skin_c": 33}]},
                   headers={"Authorization": "Bearer xxxxxxxxxxxxxxxxxxxxxxxx"})
        assert r.status_code == 401

        # validatsiya: namlik > 100
        r = c.post("/api/measure", json={"readings": [{"age_s": 0, "rh": 140}]},
                   headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 422

        # normal 26 soat -> ogohlantirish yo'q
        normal = make_readings(26, 300, "normal")
        r = c.post("/api/measure", json={"fw": "t", "readings": normal}, headers={"Authorization": f"Bearer {token}"})
        js = r.json()
        assert r.status_code == 200 and js["accepted"] == len(normal) and js["alerts"] == [] and js["interval_s"] == 300

        # qayta yuborish (javob yo'qolgan holat) -> dublikat saqlanmaydi
        r = c.post("/api/measure", json={"readings": normal[-5:]}, headers={"Authorization": f"Bearer {token}"})
        assert r.json()["accepted"] == 0


def test_infection_scenario_alerts():
    with TestClient(app) as c:
        dev, token = c.portal.call(_create, "Bemor 2")
        data = make_readings(30, 300, "infeksiya")
        msgs = []
        for k in range(0, len(data), 48):          # qurilma buferi kabi bo'laklab
            r = c.post("/api/measure", json={"readings": data[k:k + 48]}, headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 200
            msgs += [(a["kind"], a["level"]) for a in r.json()["alerts"]]
        kinds = {k for k, _ in msgs}
        assert "hollanish" in kinds and "harorat" in kinds
        assert r.json()["interval_s"] == 120          # faol ogohlantirish -> tezroq o'lchash
        # cooldown: bir xil ogohlantirish takrorlanmaydi
        assert sum(1 for m in msgs if m == ("harorat", 3)) <= 1


async def _create(name):
    async with get_sessionmaker()() as s:
        return await create_device(s, name)
