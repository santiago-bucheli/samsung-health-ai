import csv, json
from pathlib import Path
from collections import defaultdict
import psycopg

exp_dir = Path(r"C:\Users\santt\Desktop\samsunghealth_hojamaru10_20261113200611")

def fval(v):
    try:
        return None if v in (None, "") else float(v)
    except Exception:
        return None

daily = defaultdict(dict)

# 1. Peso y Composicion Corporal (com.samsung.health.weight*.csv)
for w_csv in exp_dir.glob("*weight*.csv"):
    lines = w_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if len(lines) < 2:
        continue
    for r in csv.DictReader(lines[1:]):
        norm = {k.rsplit(".", 1)[-1].strip().lower(): v for k, v in r.items() if k}
        st = norm.get("start_time") or norm.get("create_time")
        if not st:
            continue
        d = st.strip()[:10]
        w = fval(norm.get("weight"))
        bf = fval(norm.get("body_fat") or norm.get("body_fat_percentage"))
        sm = fval(norm.get("skeletal_muscle") or norm.get("skeletal_muscle_mass"))
        bw = fval(norm.get("body_water") or norm.get("total_body_water"))
        ffm = fval(norm.get("fat_free_mass"))
        if w and 40 <= w <= 130:
            daily[d]["weight_kg"] = round(w, 1)
        if bf and 4 <= bf <= 50:
            daily[d]["body_fat_pct"] = round(bf, 1)
        if sm and 15 <= sm <= 90:
            daily[d]["skeletal_muscle_kg"] = round(sm, 1)
        elif ffm and 35 <= ffm <= 95:
            daily[d]["skeletal_muscle_kg"] = round(ffm, 1)
        if bw and 30 <= bw <= 80:
            daily[d]["body_water_pct"] = round(bw, 1)

# 2. SpO2 (com.samsung.health.oxygen_saturation*.csv)
spo2_days = defaultdict(list)
for ox_csv in exp_dir.glob("*oxygen_saturation*.csv"):
    lines = ox_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if len(lines) < 2:
        continue
    for r in csv.DictReader(lines[1:]):
        norm = {k.rsplit(".", 1)[-1].strip().lower(): v for k, v in r.items() if k}
        st = norm.get("start_time") or norm.get("create_time")
        sp = fval(norm.get("spo2") or norm.get("oxygen_saturation"))
        if st and sp and 85 <= sp <= 100:
            spo2_days[st.strip()[:10]].append(sp)

for d, vals in spo2_days.items():
    daily[d]["spo2_pct"] = round(sum(vals) / len(vals), 1)

# 3. Pasos, Calorias y Minutos de Actividad (day_summary y step_daily_trend)
for s_csv in list(exp_dir.glob("*day_summary*.csv")) + list(exp_dir.glob("*step_daily_trend*.csv")):
    lines = s_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if len(lines) < 2:
        continue
    for r in csv.DictReader(lines[1:]):
        norm = {k.rsplit(".", 1)[-1].strip().lower(): v for k, v in r.items() if k}
        dt = norm.get("day_time") or norm.get("start_time") or norm.get("create_time")
        if not dt or "-" not in str(dt):
            continue
        d = str(dt).strip()[:10]
        steps = fval(norm.get("step_count") or norm.get("count"))
        cal = fval(norm.get("calorie"))
        ex_ms = fval(norm.get("exercise_time") or norm.get("active_time"))
        if steps and steps > (daily[d].get("steps") or 0):
            daily[d]["steps"] = int(steps)
        if cal and cal > (daily[d].get("active_calories") or 0):
            daily[d]["active_calories"] = round(cal, 0)
        if ex_ms and ex_ms > 0:
            mins = round(ex_ms / 60000.0, 0) if ex_ms > 1000 else round(ex_ms, 0)
            if mins <= 600:
                daily[d]["exercise_min"] = mins

conn = psycopg.connect("postgresql://health_user:health_pass@localhost:5432/health_db", autocommit=True)
with conn.cursor() as cur:
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS body_fat_pct REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS skeletal_muscle_kg REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS body_water_pct REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS spo2_pct REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS active_calories REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS exercise_min REAL;")

    for d, v in sorted(daily.items()):
        cur.execute("""
            INSERT INTO telemetry.daily_metrics
                (date, steps, weight_kg, body_fat_pct, skeletal_muscle_kg, body_water_pct, spo2_pct, active_calories, exercise_min)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (date) DO UPDATE SET
                steps = COALESCE(EXCLUDED.steps, telemetry.daily_metrics.steps),
                weight_kg = COALESCE(EXCLUDED.weight_kg, telemetry.daily_metrics.weight_kg),
                body_fat_pct = COALESCE(EXCLUDED.body_fat_pct, telemetry.daily_metrics.body_fat_pct),
                skeletal_muscle_kg = COALESCE(EXCLUDED.skeletal_muscle_kg, telemetry.daily_metrics.skeletal_muscle_kg),
                body_water_pct = COALESCE(EXCLUDED.body_water_pct, telemetry.daily_metrics.body_water_pct),
                spo2_pct = COALESCE(EXCLUDED.spo2_pct, telemetry.daily_metrics.spo2_pct),
                active_calories = COALESCE(EXCLUDED.active_calories, telemetry.daily_metrics.active_calories),
                exercise_min = COALESCE(EXCLUDED.exercise_min, telemetry.daily_metrics.exercise_min);
        """, (
            d, v.get("steps"), v.get("weight_kg"), v.get("body_fat_pct"),
            v.get("skeletal_muscle_kg"), v.get("body_water_pct"),
            v.get("spo2_pct"), v.get("active_calories"), v.get("exercise_min")
        ))

print(f"Ingestados {len(daily)} dias con metricas extendidas (Peso/Grasa/SpO2/Pasos/Kcal).")
