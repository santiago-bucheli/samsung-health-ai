"""Simula 30 días de datos de un Galaxy Watch 7 y los envía al backend.
Uso: python sample_data/seed_mock_data.py [URL]   (stdlib only)"""
import json
import random
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000/api/v1/ingest/health-connect"
random.seed(42)
TZ = timezone(timedelta(hours=1))
today = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
iso = lambda d: d.isoformat()

running, sleep, daily, nutrition = [], [], [], []
vo2 = 46.0
for i in range(30, 0, -1):
    day = today - timedelta(days=i)
    # Métricas diarias
    is_run = day.weekday() in (1, 3, 5)
    steps = random.randint(6500, 11500) + (4500 if is_run else 0)
    daily.append(dict(
        date=day.date().isoformat(), steps=steps,
        resting_hr=int(random.gauss(55, 2)), avg_hrv_ms=round(random.gauss(62, 8), 1),
        active_calories=round(steps * 0.045 + random.uniform(50, 150), 1),
        distance_m=round(steps * 0.78, 1), vo2max=round(vo2, 1),
        weight_kg=round(random.gauss(72.5, 0.4), 1), spo2_avg=round(random.uniform(95, 99), 1)))
    # Running
    if is_run:
        start = day.replace(hour=random.choice([7, 18]), minute=random.randint(0, 45))
        km = round(random.uniform(5, 12), 2)
        pace = random.uniform(300, 345)  # s/km
        dur = int(km * pace)
        vo2 += random.uniform(-0.1, 0.25)
        zones = [0.05, 0.2, 0.4, 0.3, 0.05]
        zs = [int(dur * z * random.uniform(0.9, 1.1)) for z in zones]
        running.append(dict(
            started_at=iso(start), ended_at=iso(start + timedelta(seconds=dur)),
            duration_s=dur, distance_m=round(km * 1000, 1),
            avg_hr=int(random.gauss(158, 4)), max_hr=int(random.gauss(177, 3)),
            avg_cadence=int(random.gauss(172, 3)), vo2max=round(vo2, 1),
            calories=round(km * 68 + random.uniform(-20, 20), 1),
            hr_zones=dict(zone1_s=zs[0], zone2_s=zs[1], zone3_s=zs[2], zone4_s=zs[3], zone5_s=zs[4])))
    # Sueño (noche que termina este día)
    t = (day - timedelta(days=1)).replace(hour=23, minute=random.randint(0, 40)) + timedelta(minutes=random.randint(-30, 40))
    end_target = t + timedelta(hours=random.uniform(6.3, 8.2))
    stages, cur, cycle = [], t, 0
    while cur < end_target:
        for stg, mins in (("light", 25), ("deep", 20 if cycle < 3 else 8), ("light", 15), ("rem", 10 + 6 * cycle)):
            m = max(3, int(mins * random.uniform(0.7, 1.3)))
            e = min(cur + timedelta(minutes=m), end_target)
            if e > cur:
                stages.append(dict(start=iso(cur), end=iso(e), stage=stg)); cur = e
            if random.random() < 0.08 and cur < end_target:
                e = min(cur + timedelta(minutes=random.randint(2, 6)), end_target)
                stages.append(dict(start=iso(cur), end=iso(e), stage="awake")); cur = e
        cycle += 1
    sleep.append(dict(session_id=f"sleep-{day.date()}", stages=stages))
    # Nutrición
    for meal, hr, kcal in (("breakfast", 8, 500), ("lunch", 14, 750), ("dinner", 21, 700)):
        nutrition.append(dict(
            logged_at=iso(day.replace(hour=hr, minute=random.randint(0, 30))), meal_type=meal,
            calories=round(kcal * random.uniform(0.85, 1.2)), protein_g=round(random.uniform(25, 45), 1),
            carbs_g=round(random.uniform(50, 100), 1), fat_g=round(random.uniform(15, 35), 1),
            water_ml=round(random.uniform(200, 500))))

payload = dict(sleep=sleep, running=running, daily_metrics=daily, nutrition=nutrition)
req = urllib.request.Request(URL, json.dumps(payload).encode(), {"Content-Type": "application/json"})
with urllib.request.urlopen(req) as r:
    print(r.status, r.read().decode())
