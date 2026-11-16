"""Generador de datos biométricos sintéticos completos para despliegue público en GitHub."""
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "rag"))

from common import get_conn  # noqa: E402


def generate_mock_telemetry(days: int = 90) -> None:
    print(f"Generando {days} días de telemetría biométrica sintética...")
    tz = timezone(timedelta(hours=1))
    now_local = datetime.now(tz)
    base_date = now_local.date() - timedelta(days=days - 1)

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE SCHEMA IF NOT EXISTS telemetry;")
            cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS stress_score REAL;")
            cur.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS ages_index REAL;")

            # 1. Métricas diarias (HRV, RHR, BIA, Estrés, AGEs, Pasos)
            weight = 68.8
            fat = 18.2
            for i in range(days):
                d = base_date + timedelta(days=i)
                steps = random.randint(7200, 13400)
                rhr = round(random.uniform(50.0, 57.0), 1)
                hrv_day = round(random.uniform(112.0, 138.0), 1)
                weight = round(max(66.5, min(70.0, weight + random.uniform(-0.08, 0.06))), 1)
                fat = round(max(16.2, min(19.0, fat + random.uniform(-0.05, 0.03))), 1)
                muscle = round(weight * (1 - fat / 100.0) * 0.74, 1)
                water = round(random.uniform(57.5, 60.5), 1)
                spo2 = round(random.uniform(96.0, 99.0), 1)
                cals = round(1720 + steps * 0.048, 1)
                stress = round(random.uniform(22.0, 44.0), 1)
                ages = round(random.uniform(1.58, 1.88), 2)

                cur.execute(
                    """
                    INSERT INTO telemetry.daily_metrics
                        (date, steps, resting_hr, avg_hrv_ms, hrv_day_ms, hrv_night_ms,
                         weight_kg, body_fat_pct, skeletal_muscle_kg, body_water_pct,
                         spo2_pct, active_calories, exercise_min, stress_score, ages_index)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (date) DO UPDATE SET
                        steps = EXCLUDED.steps,
                        resting_hr = EXCLUDED.resting_hr,
                        hrv_day_ms = EXCLUDED.hrv_day_ms,
                        body_fat_pct = EXCLUDED.body_fat_pct,
                        stress_score = EXCLUDED.stress_score,
                        ages_index = EXCLUDED.ages_index;
                    """,
                    (d, steps, rhr, hrv_day, hrv_day, round(hrv_day - 6, 1),
                     weight, fat, muscle, water, spo2, cals, random.randint(30, 65), stress, ages),
                )

                # 2. Fases de sueño (Deep, REM, Light, Awake)
                bed_start = datetime(d.year, d.month, d.day, 23, 30, tzinfo=tz) - timedelta(days=1)
                deep_m = random.randint(85, 115)
                rem_m = random.randint(90, 120)
                light_m = random.randint(210, 260)
                awake_m = random.randint(12, 28)

                cur.execute(
                    "DELETE FROM telemetry.sleep_stages WHERE stage_start >= %s AND stage_end <= %s;",
                    (bed_start, bed_start + timedelta(hours=10)),
                )
                cursor_t = bed_start
                for stage_name, mins in (("light", light_m // 2), ("deep", deep_m), ("rem", rem_m), ("light", light_m // 2), ("awake", awake_m)):
                    end_t = cursor_t + timedelta(minutes=mins)
                    cur.execute(
                        "INSERT INTO telemetry.sleep_stages (stage_start, stage_end, stage) VALUES (%s, %s, %s);",
                        (cursor_t, end_t, stage_name),
                    )
                    cursor_t = end_t

                # 3. Sesiones de running (cada 3 días)
                if i % 3 == 0:
                    run_start = datetime(d.year, d.month, d.day, 18, 15, tzinfo=tz)
                    dist_m = random.choice([5000.0, 7500.0, 10000.0])
                    pace_s = random.uniform(275.0, 315.0)
                    dur_s = int((dist_m / 1000.0) * pace_s)
                    run_end = run_start + timedelta(seconds=dur_s)
                    cad = random.randint(168, 176)
                    avg_hr = random.randint(152, 168)
                    vo2 = round(random.uniform(48.5, 51.2), 1)
                    cur.execute(
                        """
                        INSERT INTO telemetry.running_sessions
                            (started_at, ended_at, distance_m, duration_s, avg_pace_s_km,
                             avg_cadence, avg_hr, max_hr, vo2max,
                             hr_zone1_s, hr_zone2_s, hr_zone3_s, hr_zone4_s, hr_zone5_s)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT DO NOTHING;
                        """,
                        (run_start, run_end, dist_m, dur_s, pace_s, cad, avg_hr, avg_hr + 16, vo2,
                         int(dur_s * 0.1), int(dur_s * 0.35), int(dur_s * 0.35), int(dur_s * 0.15), int(dur_s * 0.05)),
                    )

            # 4. Registros de nutrición de ejemplo para el día actual
            sample_meals = [
                (now_local - timedelta(hours=5), "Desayuno", 540, 34.0, 58.0, 18.0, "3 huevos revueltos + 60g avena + 150g arándanos"),
                (now_local - timedelta(hours=2), "Almuerzo", 680, 48.0, 72.0, 21.0, "Pechuga de pollo al vapor + arroz basmati + aguacate"),
                (now_local - timedelta(minutes=30), "Post-entreno", 290, 28.0, 35.0, 4.0, "Batido whey + plátano + 5g creatina monohidrato"),
            ]
            for ts_m, m_type, kcal, pr, cb, ft, notes in sample_meals:
                cur.execute(
                    """
                    INSERT INTO telemetry.nutrition_logs
                        (logged_at, meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s);
                    """,
                    (ts_m, m_type, kcal, pr, cb, ft, notes),
                )

        conn.commit()
    print("¡Telemetría sintética completa generada con éxito en PostgreSQL!")


if __name__ == "__main__":
    generate_mock_telemetry(90)