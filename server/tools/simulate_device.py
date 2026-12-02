"""Qurilma simulyatori: real qurilmasiz serverni va botni sinash.

  python -m tools.simulate_device --url http://localhost:8000 --token TOKEN --hours 30 --scenario infeksiya

Ssenariylar:  normal | hollanish | infeksiya  (faqat sinov uchun sun'iy ma'lumot)
Ma'lumot bitta paketda "age_s" bilan yuboriladi (qurilma buferi kabi).
"""
import argparse
import math
import random

import httpx


def make_readings(hours: float, step_s: int, scenario: str, seed: int = 1):
    rnd = random.Random(seed)
    n = int(hours * 3600 / step_s)
    out = []
    for i in range(n):
        h = i * step_s / 3600
        skin = 33.6 + 0.35 * math.sin(2 * math.pi * h / 24) + rnd.gauss(0, 0.08)
        rh = min(99.0, 70 + 25 * (1 - math.exp(-h / 3)) + rnd.gauss(0, 1.0))
        state, ohm = 0, None
        if scenario in ("hollanish", "infeksiya") and h > hours - 6:
            state, ohm = 1, 600_000.0
        if scenario in ("hollanish", "infeksiya") and h > hours - 3:
            state, ohm = 2, 60_000.0
        if scenario == "infeksiya" and h > hours - 2.5:
            skin += min(2.4, (h - (hours - 2.5)) * 1.2)
        out.append({"age_s": int((n - 1 - i) * step_s), "skin_c": round(skin, 2), "air_c": round(skin - 2.1, 2),
                    "rh": round(rh, 1), "electrode_ohm": ohm, "electrode_state": state, "battery_mv": 3950})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--token", required=True)
    ap.add_argument("--hours", type=float, default=30)
    ap.add_argument("--step", type=int, default=300)
    ap.add_argument("--scenario", default="normal", choices=["normal", "hollanish", "infeksiya"])
    a = ap.parse_args()
    readings = make_readings(a.hours, a.step, a.scenario)
    # bir necha paketda (qurilma buferi 48 ta)
    for k in range(0, len(readings), 48):
        part = readings[k:k + 48]
        body = {"fw": "sim", "boot": k // 48 + 1, "dropped": 0, "rssi": -55, "readings": part}
        r = httpx.post(a.url.rstrip("/") + "/api/measure", json=body,
                       headers={"Authorization": f"Bearer {a.token}"}, timeout=30)
        r.raise_for_status()
        js = r.json()
        print(f"paket {k // 48 + 1}: {js['accepted']} qabul, interval {js['interval_s']} s, "
              f"ogohlantirish: {[x['message'] for x in js['alerts']]}")


if __name__ == "__main__":
    main()
