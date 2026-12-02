from datetime import datetime, timedelta

from app.analysis import Point, analyze, modified_z, skin_baseline
from app.config import Settings

S = Settings(bot_token="", database_url="sqlite+aiosqlite://")
T0 = datetime(2026, 12, 1, 0, 0)


def series(hours=26, step_min=5, skin=33.5, rh=80.0, state=0):
    n = int(hours * 60 / step_min)
    return [Point(T0 + timedelta(minutes=i * step_min), skin, skin - 2, rh, None, state) for i in range(n)]


def kinds(f):
    return {(x.kind, x.level) for x in f}


def test_normal_no_alert():
    pts = series()
    assert analyze(pts, S) == []
    assert abs(skin_baseline(pts, S) - 33.5) < 1e-9


def test_temperature_rise_levels():
    pts = series()
    for p in pts[-6:]:            # oxirgi 30 daqiqa
        p.skin_c = 34.7
    assert ("harorat", 2) in kinds(analyze(pts, S))
    for p in pts[-6:]:
        p.skin_c = 35.8
    assert ("harorat", 3) in kinds(analyze(pts, S))


def test_no_baseline_with_little_data():
    pts = series(hours=1)
    pts[-1].skin_c = 36.0
    assert all(f.kind != "harorat" for f in analyze(pts, S))


def test_detached_sensor():
    pts = series()
    for p in pts[-6:]:
        p.skin_c = 27.0
    k = kinds(analyze(pts, S))
    assert ("datchik", 1) in k and not any(x[0] == "harorat" for x in k)


def test_wet_transition_and_batch():
    pts = series()
    pts[-1].electrode_state = 2
    assert ("hollanish", 2) in kinds(analyze(pts, S))
    # bufer: ho'llanish paket ichida bo'lgan, oxirgisi ham ho'l -> baribir topiladi
    pts = series()
    for p in pts[-5:]:
        p.electrode_state = 3
    assert ("hollanish", 2) not in kinds(analyze(pts, S))           # eski usul (faqat oxirgi 2 ta) o'tkazib yuboradi
    assert ("hollanish", 3) in kinds(analyze(pts, S, new_from=pts[-5].t))


def test_rh_saturation():
    pts = series(rh=97.0)
    assert ("namlik", 1) in kinds(analyze(pts, S))
    pts = series(rh=97.0)
    pts[-3].rh = 90
    assert ("namlik", 1) not in kinds(analyze(pts, S))


def test_sensor_faults_and_battery():
    pts = series()
    for p in pts[-3:]:
        p.rh = None
        p.skin_c = None
    k = kinds(analyze(pts, S, battery_mv=3400))
    assert ("sensor", 1) in k and ("batareya", 2) in k


def test_modified_z():
    vals = [33.5 + 0.05 * ((i % 5) - 2) for i in range(100)]
    assert modified_z(vals, 33.5) is not None and abs(modified_z(vals, 33.5)) < 1
    assert modified_z(vals, 34.5) > 3.5
    assert modified_z(vals[:10], 40) is None


def test_sudden_spike_zscore():
    pts = series()
    for i, p in enumerate(pts):
        p.skin_c = 33.5 + 0.05 * ((i % 5) - 2)
    pts[-1].skin_c = 34.3          # oxirgi 30 daq. medianasi deyarli o'zgarmaydi, lekin bitta keskin sakrash
    assert ("noodatiy", 2) in kinds(analyze(pts, S))
