import csv, json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import defaultdict
import psycopg

exp_dir = Path(r"C:\Users\santt\Desktop\samsunghealth_hojamaru10_20261113200611")
jsons_dir = exp_dir / "jsons"
tz_es = timezone(timedelta(hours=2))

day_hrv = defaultdict(list)
night_hrv = defaultdict(list)

for jf in jsons_dir.rglob("*.binning_data.json"):
    try:
        data = json.loads(jf.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data or "rmssd" not in data[0]:
            continue
        for item in data:
            ts, rmssd = item.get("start_time"), item.get("rmssd")
            if ts and rmssd:
                dt = datetime.fromtimestamp(ts / 1000.0, tz=tz_es)
                d_str = dt.date().isoformat()
                if 6 <= dt.hour < 22:
                    day_hrv[d_str].append(float(rmssd))
                else:
                    night_hrv[d_str].append(float(rmssd))
    except Exception:
        pass

rhr_by_day = defaultdict(list)
for hr_csv in exp_dir.glob("*heart_rate*.csv"):
    if "recovery" in hr_csv.name or "alerted" in hr_csv.name:
        continue
    lines = hr_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if len(lines) < 2:
        continue
    for r in csv.DictReader(lines[1:]):
        norm = {k.rsplit(".", 1)[-1].strip().lower(): v for k, v in r.items() if k}
        st = norm.get("start_time")
        hr = norm.get("heart_rate") or norm.get("min")
        try:
            if st and hr:
                val = float(hr)
                if 38 <= val <= 95:
                    d_str = st.strip()[:10]
                    rhr_by_day[d_str].append(val)
        except Exception:
            pass

conn = psycopg.connect("postgresql://health_user:health_pass@localhost:5432/health_db", autocommit=True)
with conn.cursor() as cur:
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS hrv_day_ms REAL;")
    cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS hrv_night_ms REAL;")
    all_dates = sorted(set(day_hrv.keys()) | set(night_hrv.keys()) | set(rhr_by_day.keys()))
    for d in all_dates:
        hd = round(sum(day_hrv[d])/len(day_hrv[d]), 1) if day_hrv[d] else None
        hn = round(sum(night_hrv[d])/len(night_hrv[d]), 1) if night_hrv[d] else None
        avg_h = hd if hd is not None else hn
        rhr = None
        if rhr_by_day[d]:
            s_hr = sorted(rhr_by_day[d])
            rhr = int(round(s_hr[max(0, int(len(s_hr)*0.10))]))
        cur.execute("""
            INSERT INTO telemetry.daily_metrics (date, avg_hrv_ms, hrv_day_ms, hrv_night_ms, resting_hr)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (date) DO UPDATE SET
                avg_hrv_ms = COALESCE(EXCLUDED.avg_hrv_ms, telemetry.daily_metrics.avg_hrv_ms),
                hrv_day_ms = COALESCE(EXCLUDED.hrv_day_ms, telemetry.daily_metrics.hrv_day_ms),
                hrv_night_ms = COALESCE(EXCLUDED.hrv_night_ms, telemetry.daily_metrics.hrv_night_ms),
                resting_hr = COALESCE(EXCLUDED.resting_hr, telemetry.daily_metrics.resting_hr);
        """, (d, avg_h, hd, hn, rhr))

print(f"Actualizados {len(all_dates)} dias (Con HRV Diurno: {len(day_hrv)}, Nocturno: {len(night_hrv)}, RHR: {len(rhr_by_day)})")
