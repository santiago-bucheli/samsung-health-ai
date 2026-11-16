"""Parsers de exportaciones de Samsung Health (CSV/JSON/ZIP) y payloads flexibles de Android Health Connect.

Todas las funciones devuelven un lote normalizado compatible con HealthConnectBatch:
    {"sleep": [...], "running": [...], "daily_metrics": [...], "nutrition": [...]}
"""
import csv
import io
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SAMSUNG_STAGE = {40001: "awake", 40002: "light", 40003: "deep", 40004: "rem"}
HC_STAGE = {1: "awake", 2: "light", 3: "awake", 4: "light", 5: "deep", 6: "rem", 7: "awake"}
HC_STAGE_STR = {"awake": "awake", "awake_in_bed": "awake", "out_of_bed": "awake", "sleeping": "light", "light": "light",
                "deep": "deep", "rem": "rem"}
RUNNING_SAMSUNG = {1001, 1002}            # exercise_type de correr en Samsung Health
RUNNING_HC = {56, 57, 58}           # EXERCISE_TYPE_RUNNING / RUNNING_TREADMILL / ...


def empty_batch() -> dict:
    return {"sleep": [], "running": [], "daily_metrics": [], "nutrition": []}


def merge(a: dict, b: dict) -> dict:
    for k in a:
        a[k].extend(b.get(k, []))
    return a


# ------------------------------------------------------------------ utilidades
def _f(v: Any) -> float | None:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _i(v: Any) -> int | None:
    x = _f(v)
    return None if x is None else int(round(x))


def _dt(v: Any) -> datetime | None:
    """Acepta ISO-8601, 'YYYY-MM-DD HH:MM:SS(.fff)' (UTC, formato Samsung) y epoch en ms/s."""
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)) or re.fullmatch(r"\d{10,13}", str(v)):
        n = float(v)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, tz=timezone.utc)
    s = str(v).strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s.replace(" ", "T"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _short(key: str) -> str:
    """'com.samsung.health.exercise.start_time' -> 'start_time'."""
    return key.rsplit(".", 1)[-1].strip().lower()


def _norm_row(row: dict) -> dict:
    return {_short(k): v for k, v in row.items() if k}


# ------------------------------------------------------------------ Samsung Health
def parse_samsung_rows(kind: str, rows: list[dict]) -> dict:
    """kind: nombre del dataset ('exercise', 'sleep', 'sleep_stage', 'step_daily_trend', 'weight', ...)."""
    out = empty_batch()
    rows = [_norm_row(r) for r in rows]
    kind = kind.lower()
    if kind.endswith("sleep_stage"):
        by_session: dict[str, list] = defaultdict(list)
        for r in rows:
            st, en = _dt(r.get("start_time")), _dt(r.get("end_time"))
            stage = SAMSUNG_STAGE.get(_i(r.get("stage")))
            if st and en and stage and en > st:
                by_session[str(r.get("sleep_id") or r.get("datauuid") or st.date())].append(
                    {"start": st.isoformat(), "end": en.isoformat(), "stage": stage})
        for sid, stages in by_session.items():
            out["sleep"].append({"session_id": sid, "stages": sorted(stages, key=lambda x: x["start"])})
    elif kind.endswith("exercise") or kind.endswith(".exercise"):
        for r in rows:
            if _i(r.get("exercise_type")) not in RUNNING_SAMSUNG:
                continue
            st = _dt(r.get("start_time"))
            dur = (_f(r.get("duration")) or 0) / 1000
            en = _dt(r.get("end_time")) or (st + timedelta(seconds=dur) if st else None)
            dist = _f(r.get("distance")) or 0
            if not st or dur <= 0:
                continue
            out["running"].append({
                "started_at": st.isoformat(), "ended_at": en.isoformat(), "duration_s": int(dur), "distance_m": dist,
                "avg_hr": _i(r.get("mean_heart_rate")), "max_hr": _i(r.get("max_heart_rate")),
                "avg_cadence": _i(r.get("mean_cadence")), "vo2max": _f(r.get("vo2_max")),
                "calories": _f(r.get("calorie"))})
    elif ("step_daily_trend" in kind or "day_summary" in kind):
        days: dict[str, dict] = {}
        for r in rows:
            d = _dt(r.get("day_time"))
            if not d:
                continue
            key = d.date().isoformat()
            steps = (_i(r.get("count")) or _i(r.get("step_count"))) or 0
            if key not in days or steps > (days[key]["steps"] or 0):
                days[key] = {"date": key, "steps": steps, "distance_m": _f(r.get("distance")),
                             "active_calories": _f(r.get("calorie"))}
        out["daily_metrics"].extend(days.values())
    elif kind.endswith("weight"):
        for r in rows:
            d, w = _dt(r.get("start_time")), _f(r.get("weight"))
            if d and w:
                out["daily_metrics"].append({"date": d.date().isoformat(), "weight_kg": w})
    elif kind.endswith("food_intake") or kind.endswith("nutrition"):
        for r in rows:
            d = _dt(r.get("start_time") or r.get("create_time"))
            if d:
                out["nutrition"].append({"logged_at": d.isoformat(), "meal_type": str(r.get("meal_type") or "unknown"),
                                         "calories": _f(r.get("calorie")), "protein_g": _f(r.get("protein")),
                                         "carbs_g": _f(r.get("carbohydrate")), "fat_g": _f(r.get("total_fat"))})
    # 'sleep' (sesiÃ³n agregada) no aporta fases: se ignora a favor de sleep_stage.
    return out


def _kind_from_name(name: str, first_cell: str = "") -> str:
    base = first_cell or Path(name).stem
    m = re.search(r"(com\.samsung\.[\w.]+)", base)
    base = m.group(1) if m else base
    base = re.sub(r"\.\d{8,}.*$", "", base)      # sufijo de fecha de exportaciÃ³n
    return base


def parse_samsung_csv(text: str, filename: str = "") -> dict:
    """CSV de Samsung Health: lÃ­nea 1 = metadatos ('com.samsung.shealth.exercise,6314016,3'), lÃ­nea 2 = cabecera."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines:
        return empty_batch()
    first = next(csv.reader([lines[0]]))
    if first and first[0].startswith("com.samsung"):
        kind = _kind_from_name(filename, first[0])
        body = "\n".join(lines[1:])
    else:
        kind, body = _kind_from_name(filename), "\n".join(lines)
    rows = list(csv.DictReader(io.StringIO(body)))
    return parse_samsung_rows(kind, rows)


# ------------------------------------------------------------------ Health Connect (flexible)
def _hc_stage(v: Any) -> str | None:
    if isinstance(v, (int, float)):
        return HC_STAGE.get(int(v))
    return HC_STAGE_STR.get(str(v).lower().replace("stage_type_", ""))


def _g(d: dict, *names: str) -> Any:
    """Busca la primera clave presente (camelCase, snake_case, etc.)."""
    low = {k.lower().replace("_", ""): v for k, v in d.items()}
    for n in names:
        v = low.get(n.lower().replace("_", ""))
        if v is not None:
            return v
    return None


def parse_health_connect_json(data: Any) -> dict:
    """Acepta: lote nativo {'sleep','running','daily_metrics','nutrition'}, {'records':[...]}, {'data':[...]} o lista de records."""
    if isinstance(data, dict) and any(k in data for k in ("sleep", "running", "daily_metrics", "nutrition")):
        out = empty_batch()
        for k in out:
            out[k] = list(data.get(k) or [])
        return out
    if isinstance(data, dict):
        sam = {k: v for k, v in data.items() if k.startswith("com.samsung") and isinstance(v, list)}
        if sam:
            out = empty_batch()
            for k, rows in sam.items():
                merge(out, parse_samsung_rows(_kind_from_name("", k), rows))
            return out
        data = data.get("records") or data.get("data") or []
    out = empty_batch()
    steps_by_day: dict[str, int] = defaultdict(int)
    daily: dict[str, dict] = defaultdict(dict)
    for rec in data if isinstance(data, list) else []:
        if not isinstance(rec, dict):
            continue
        t = str(_g(rec, "type", "recordType") or "").lower().replace("record", "").replace("_", "")
        st, en = _dt(_g(rec, "startTime", "start_time", "start")), _dt(_g(rec, "endTime", "end_time", "end"))
        if t in ("sleepsession", "sleep"):
            stages = []
            for s in _g(rec, "stages") or []:
                ss, se, sg = _dt(_g(s, "startTime", "start")), _dt(_g(s, "endTime", "end")), _hc_stage(_g(s, "stage", "type"))
                if ss and se and sg and se > ss:
                    stages.append({"start": ss.isoformat(), "end": se.isoformat(), "stage": sg})
            if stages:
                out["sleep"].append({"session_id": str(_g(rec, "id", "sessionId") or st), "stages": stages})
        elif t in ("exercisesession", "exercise", "running"):
            et = _g(rec, "exerciseType", "exercise_type")
            is_run = t == "running" or str(et).lower() in ("running", "running_treadmill") or _i(et) in RUNNING_HC
            if is_run and st and en and en > st:
                out["running"].append({
                    "started_at": st.isoformat(), "ended_at": en.isoformat(),
                    "duration_s": int((en - st).total_seconds()),
                    "distance_m": _f(_g(rec, "distanceMeters", "distance_m", "distance")) or 0,
                    "avg_hr": _i(_g(rec, "avgHeartRate", "avg_hr", "averageHeartRate")),
                    "max_hr": _i(_g(rec, "maxHeartRate", "max_hr")),
                    "avg_cadence": _i(_g(rec, "avgCadence", "avg_cadence", "cadence")),
                    "vo2max": _f(_g(rec, "vo2Max", "vo2max")),
                    "calories": _f(_g(rec, "calories", "activeCalories"))})
        elif t == "steps" and st:
            steps_by_day[st.date().isoformat()] += _i(_g(rec, "count", "steps")) or 0
        elif t == "restingheartrate":
            d = _dt(_g(rec, "time", "startTime"))
            if d:
                daily[d.date().isoformat()]["resting_hr"] = _i(_g(rec, "beatsPerMinute", "bpm"))
        elif t.startswith("heartratevariability"):
            d = _dt(_g(rec, "time", "startTime"))
            if d:
                daily[d.date().isoformat()]["avg_hrv_ms"] = _f(_g(rec, "heartRateVariabilityMillis", "rmssd", "hrv"))
        elif t == "vo2max":
            d = _dt(_g(rec, "time", "startTime"))
            if d:
                daily[d.date().isoformat()]["vo2max"] = _f(_g(rec, "vo2MillilitersPerMinuteKilogram", "vo2max"))
        elif t == "weight":
            d = _dt(_g(rec, "time", "startTime"))
            if d:
                daily[d.date().isoformat()]["weight_kg"] = _f(_g(rec, "weightKg", "weight"))
        elif t == "nutrition" and st:
            out["nutrition"].append({"logged_at": st.isoformat(), "meal_type": str(_g(rec, "mealType") or "unknown"),
                                     "calories": _f(_g(rec, "energyKcal", "calories")), "protein_g": _f(_g(rec, "proteinGrams", "protein_g")),
                                     "carbs_g": _f(_g(rec, "carbsGrams", "carbs_g")), "fat_g": _f(_g(rec, "fatGrams", "fat_g"))})
    for day, n in steps_by_day.items():
        daily[day]["steps"] = n
    out["daily_metrics"] = [{"date": d, **v} for d, v in daily.items()]
    return out


# ------------------------------------------------------------------ punto de entrada
def _dedupe_daily(batch: dict) -> dict:
    """Fusiona varias filas del mismo dÃ­a (p. ej. steps + weight) en una sola."""
    merged: dict[str, dict] = {}
    for d in batch["daily_metrics"]:
        merged.setdefault(d["date"], {"date": d["date"]}).update({k: v for k, v in d.items() if v is not None})
    batch["daily_metrics"] = list(merged.values())
    return batch


def parse_bytes(content: bytes, filename: str) -> dict:
    """Parsea un archivo (.csv, .json, .zip) y devuelve el lote normalizado."""
    ext = Path(filename).suffix.lower()
    if ext == ".zip":
        out = empty_batch()
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            for name in z.namelist():
                if name.endswith("/") or Path(name).suffix.lower() not in (".csv", ".json"):
                    continue
                merge(out, parse_bytes(z.read(name), name))
        return _dedupe_daily(out)
    if ext == ".csv":
        return _dedupe_daily(parse_samsung_csv(content.decode("utf-8-sig", errors="replace"), filename))
    if ext == ".json":
        data = json.loads(content.decode("utf-8-sig"))
        if isinstance(data, list) and data and isinstance(data[0], dict) and any(k.startswith("com.samsung") for k in data[0]):
            return _dedupe_daily(parse_samsung_rows(_kind_from_name(filename), data))
        return _dedupe_daily(parse_health_connect_json(data))
    raise ValueError(f"Formato no soportado: {filename}")


def parse_file(path: Path) -> dict:
    return parse_bytes(Path(path).read_bytes(), Path(path).name)

