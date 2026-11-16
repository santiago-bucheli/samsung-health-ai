import json, urllib.request
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import defaultdict

exp_dir = Path(r"C:\Users\santt\Desktop\samsunghealth_hojamaru10_20261113200611")
jsons_dir = exp_dir / "jsons"
tz_es = timezone(timedelta(hours=2))

all_rmssd = defaultdict(list)
daytime_rmssd = defaultdict(list)
night_rmssd = defaultdict(list)

for jf in jsons_dir.rglob("*.binning_data.json"):
    try:
        data = json.loads(jf.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data or "rmssd" not in data[0]:
            continue
        for item in data:
            ts = item.get("start_time")
            rmssd = item.get("rmssd")
            if ts and rmssd:
                dt = datetime.fromtimestamp(ts / 1000.0, tz=tz_es)
                d_str = dt.date().isoformat()
                all_rmssd[d_str].append(float(rmssd))
                if 6 <= dt.hour < 22:
                    daytime_rmssd[d_str].append(float(rmssd))
                else:
                    night_rmssd[d_str].append(float(rmssd))
    except Exception:
        pass

print(f"Total dias con HRV: {len(all_rmssd)} | Dias con lecturas diurnas (06h-22h): {len(daytime_rmssd)}")
for d in sorted(all_rmssd.keys())[-10:]:
    m_all = round(sum(all_rmssd[d])/len(all_rmssd[d]), 1)
    m_day = round(sum(daytime_rmssd[d])/len(daytime_rmssd[d]), 1) if daytime_rmssd[d] else None
    m_night = round(sum(night_rmssd[d])/len(night_rmssd[d]), 1) if night_rmssd[d] else None
    print(f"  {d} -> Global: {m_all} ms | Diurno (06-22h): {m_day} ms ({len(daytime_rmssd[d])} muestras) | Nocturno: {m_night} ms ({len(night_rmssd[d])} muestras)")

metrics = []
for d in all_rmssd:
    pref = daytime_rmssd[d] if daytime_rmssd[d] else all_rmssd[d]
    metrics.append({"date": d, "avg_hrv_ms": round(sum(pref)/len(pref), 1)})

if metrics:
    batch = {"sleep": [], "running": [], "daily_metrics": metrics, "nutrition": []}
    req = urllib.request.Request(
        "http://localhost:8001/api/v1/ingest/health-connect",
        data=json.dumps(batch).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    print("API:", urllib.request.urlopen(req, timeout=60).read().decode())
