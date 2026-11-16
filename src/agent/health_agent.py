"""Agente biométrico: LangGraph (planner → MCP executor → synthesizer) con cliente MCP real por stdio
y Function Calling nativo de google-genai."""
import asyncio
import json
import operator
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, TypedDict

from google.genai import types
from langgraph.graph import END, START, StateGraph
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "rag"))
from common import _get_client, ensure_briefings_table, get_conn  # noqa: E402

SERVER = ROOT / "src" / "mcp_server" / "server.py"
PYTHON = str(ROOT / ".venv" / "bin" / "python") if (ROOT / ".venv" / "bin" / "python").exists() else sys.executable
MODEL_PRIORITY = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-3.5-flash", "gemini-3.1-flash-lite"]
MAX_TOOL_ROUNDS = 3

_models_cache: list[str] | None = None
_tools_cache: list[dict] | None = None


class AgentState(TypedDict, total=False):
    user_message: str
    history: list
    contents: list                                  # types.Content con function calls/responses
    pending_calls: list                             # [{"name","args"}] pedidas por el planner
    mcp_traces: Annotated[list, operator.add]
    langgraph_steps: Annotated[list, operator.add]
    rag_sources: Annotated[list, operator.add]
    rounds: int
    mode: str                                       # 'chat' | 'briefing'
    model_used: str
    answer: str


# ---------------------------------------------------------------- modelos
def available_models() -> list[str]:
    """Modelos con generateContent en la API key, ordenados por prioridad (2.5-flash / 2.0-flash primero)."""
    global _models_cache
    if _models_cache is None:
        names = {m.name.split("/")[-1] for m in _get_client().models.list()
                 if "generateContent" in (m.supported_actions or [])}
        ordered = [m for m in MODEL_PRIORITY if m in names]
        _models_cache = ordered or sorted(n for n in names if "flash" in n and "image" not in n)
    return _models_cache


def llm_call(contents: list, config: types.GenerateContentConfig) -> tuple[Any, str]:
    """Llama al mejor modelo; si falla (cuota/404/503) prueba el siguiente."""
    last = None
    for model in available_models():
        for _ in range(2):
            try:
                return _get_client().models.generate_content(model=model, contents=contents, config=config), model
            except Exception as e:  # noqa: BLE001
                last = e
                if "503" in str(e) or "UNAVAILABLE" in str(e):
                    time.sleep(2)
                    continue
                break
    raise RuntimeError(f"Ningún modelo respondió: {last}")


# ---------------------------------------------------------------- MCP
def _stdio_params() -> StdioServerParameters:
    return StdioServerParameters(command=PYTHON, args=[str(SERVER)])


def mcp_tool_declarations() -> list[dict]:
    """Descubre las herramientas del servidor MCP (cliente stdio real)."""
    global _tools_cache
    if _tools_cache is None:
        async def _list():
            async with stdio_client(_stdio_params()) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    return [{"name": t.name, "description": t.description, "schema": t.inputSchema}
                            for t in (await s.list_tools()).tools]
        _tools_cache = asyncio.run(_list())
    return _tools_cache


def _function_declarations() -> list[types.FunctionDeclaration]:
    out = []
    for t in mcp_tool_declarations():
        schema = {k: v for k, v in t["schema"].items() if k != "title"}
        for p in schema.get("properties", {}).values():
            p.pop("title", None)
        out.append(types.FunctionDeclaration(name=t["name"], description=t["description"],
                                             parameters_json_schema=schema))
    return out


PLANNER_PROMPT = """Eres el planificador de un copiloto de fisiología deportiva. Hoy es {today}.
Dispones de herramientas MCP: 4 consultan/registran la telemetría del usuario en PostgreSQL (running, sueño y recuperación,
correlación sueño-running, nutrición) y `search_scientific_knowledge` busca evidencia científica en pgvector (RAG).
Reglas:
- Para cualquier pregunta analítica, consulta SIEMPRE los datos reales del usuario (SQL) Y busca evidencia científica
  con search_scientific_knowledge (query en español, específica al tema).
- Puedes pedir varias herramientas a la vez (en paralelo) y encadenar rondas si lo necesitas.
- Usa get_and_log_nutrition con new_entry_date={today} SOLO si el usuario pide explícitamente registrar datos.
- Cuando ya tengas toda la evidencia, responde solo con la palabra LISTO."""

SYNTH_PROMPT = """Eres un Fisiólogo Deportivo y Analista Biométrico basado en evidencia. Redacta en español el diagnóstico final.
OBLIGATORIO:
- Cita cifras EXACTAS del usuario obtenidas de PostgreSQL (VO2max, cadencia, zonas FC Z1-Z5 en %, sueño Deep/REM %, RHR/HRV,
  nutrición/suplementos) y cruza cada hallazgo con la evidencia científica recuperada del RAG.
- Cita el archivo fuente del RAG con su score de similitud, p. ej. (fuente: archivo.md, similitud 0.77).
- No inventes datos que no estén en las salidas de las herramientas. Menciona limitaciones (p. ej. correlaciones débiles con pocas sesiones).
- Estructura: 1) Hallazgos con datos, 2) Qué dice la ciencia, 3) Recomendaciones accionables. Máx. ~350 palabras.
- No des consejo médico clínico."""


BRIEFING_PLANNER_PROMPT = """Eres el planificador del Morning Briefing de un copiloto de fisiología deportiva. Hoy es {today}.
Debes invocar OBLIGATORIAMENTE, en paralelo en una sola ronda: get_sleep_and_recovery(days=7), get_running_analytics(days=7),
get_and_log_nutrition(days=7) SIN new_entry_date (solo consulta) y search_scientific_knowledge (query en español sobre
recuperación, sueño profundo/REM, RHR/HRV y carga de entrenamiento, y otra sobre nutrición/suplementación de recuperación).
Cuando ya tengas los datos responde solo con la palabra LISTO."""

BRIEFING_SYNTH_PROMPT = """Eres un Fisiólogo Deportivo y Analista Biométrico basado en evidencia. Redacta en español el MORNING BRIEFING
conciso (máx. ~300 palabras) con EXACTAMENTE estos 3 bloques en markdown:
### 1. Estado de Recuperación Hoy (Sueño y SNA)
### 2. Prescripción de Entrenamiento Recomendada (Zonas FC y Ritmo)
### 3. Ajuste Nutricional / Suplementación del Día
Reglas: empieza con una línea "**Readiness Score: N/100**" usando EXACTAMENTE el score y componentes que se te dan en el mensaje
(no lo recalcules); cita cifras exactas de PostgreSQL (sueño de anoche, Deep/REM, RHR/HRV vs. su media, km y zonas de los últimos 7 días,
kcal/proteína/suplementos) y respalda cada recomendación con la evidencia del RAG citando archivo y similitud. Prescribe zonas FC
concretas (Z1-Z5 en lpm usando la FC máx observada) y ritmo orientativo según el score (<50 descanso/Z1, 50-70 Z2, >70 calidad posible).
No inventes datos ni des consejo médico clínico."""


def _history_to_contents(history: list | None) -> list:
    out = []
    for m in history or []:
        role = "user" if m.get("role") == "user" else "model"
        if m.get("content"):
            out.append(types.Content(role=role, parts=[types.Part(text=str(m["content"]))]))
    return out


# ---------------------------------------------------------------- nodos
def planner_llm(state: AgentState) -> dict:
    contents = state.get("contents") or (
        _history_to_contents(state.get("history"))
        + [types.Content(role="user", parts=[types.Part(text=state["user_message"])])])
    rounds = state.get("rounds", 0)
    if rounds >= MAX_TOOL_ROUNDS:
        return {"contents": contents, "pending_calls": [],
                "langgraph_steps": [f"planner_llm (ronda {rounds + 1}): límite de rondas alcanzado"]}
    cfg = types.GenerateContentConfig(
        system_instruction=(BRIEFING_PLANNER_PROMPT if state.get("mode") == "briefing" else PLANNER_PROMPT).format(
            today=date.today().isoformat()),
        tools=[types.Tool(function_declarations=_function_declarations())],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2)
    resp, model = llm_call(contents, cfg)
    calls = [{"name": fc.name, "args": dict(fc.args or {})} for fc in (resp.function_calls or [])]
    if calls:
        contents = contents + [resp.candidates[0].content]
    step = f"planner_llm (ronda {rounds + 1}, {model}): " + (
        "solicita " + ", ".join(c["name"] for c in calls) if calls else "evidencia completa")
    return {"contents": contents, "pending_calls": calls, "model_used": model, "langgraph_steps": [step]}


def mcp_tool_executor(state: AgentState) -> dict:
    calls = state["pending_calls"]

    async def _run():
        async with stdio_client(_stdio_params()) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()

                async def one(c):
                    t0 = time.perf_counter()
                    try:
                        res = await s.call_tool(c["name"], c["args"])
                        text, err = "".join(getattr(x, "text", "") for x in res.content), res.isError
                    except Exception as e:  # noqa: BLE001
                        text, err = f"Error: {e}", True
                    return c, text, err, (time.perf_counter() - t0) * 1000

                return await asyncio.gather(*[one(c) for c in calls])

    traces, sources, parts = [], [], []
    for c, text, err, ms in asyncio.run(_run()):
        traces.append({"tool_name": c["name"], "args": c["args"], "latency_ms": round(ms, 1), "is_error": err,
                       "output_preview": text[:300], "raw_output": text})
        if c["name"] == "search_scientific_knowledge" and not err:
            try:
                for r in json.loads(text).get("results", []):
                    sources.append({"source": r["source"], "chunk_index": r["chunk_index"],
                                    "similarity": r["similarity"], "content": r["content"]})
            except json.JSONDecodeError:
                pass
        parts.append(types.Part.from_function_response(name=c["name"], response={"result": text}))
    contents = state["contents"] + [types.Content(role="user", parts=parts)]
    step = "mcp_tool_executor: " + ", ".join(f"{t['tool_name']} ({t['latency_ms']:.0f} ms)" for t in traces)
    return {"contents": contents, "pending_calls": [], "mcp_traces": traces, "rag_sources": sources,
            "rounds": state.get("rounds", 0) + 1, "langgraph_steps": [step]}


def should_continue(state: AgentState) -> str:
    return "mcp_tool_executor" if state.get("pending_calls") else "synthesizer"


def synthesizer(state: AgentState) -> dict:
    contents = list(state["contents"]) + [types.Content(role="user", parts=[types.Part(text=(
        "Con la evidencia anterior, redacta ahora el diagnóstico final siguiendo las instrucciones."))])]
    cfg = types.GenerateContentConfig(
        system_instruction=BRIEFING_SYNTH_PROMPT if state.get("mode") == "briefing" else SYNTH_PROMPT,
        tools=[types.Tool(function_declarations=_function_declarations())],
        tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="NONE")),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.3)
    resp, model = llm_call(contents, cfg)
    return {"answer": resp.text or "", "model_used": model,
            "langgraph_steps": [f"synthesizer ({model}): diagnóstico redactado"]}


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("planner_llm", planner_llm)
    g.add_node("mcp_tool_executor", mcp_tool_executor)
    g.add_node("synthesizer", synthesizer)
    g.add_edge(START, "planner_llm")
    g.add_conditional_edges("planner_llm", should_continue,
                            {"mcp_tool_executor": "mcp_tool_executor", "synthesizer": "synthesizer"})
    g.add_edge("mcp_tool_executor", "planner_llm")
    g.add_edge("synthesizer", END)
    return g.compile()


_graph = None



def _extract_ai_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get('type') == 'text':
                parts.append(str(item.get('text', '')))
        return chr(10).join(p for p in parts if p).strip()
    return str(content or '').strip()


def run_health_agent(user_message: str, chat_history: list | None = None, mode: str = "chat") -> dict:
    global _graph
    if _graph is None:
        _graph = build_graph()
    out = _graph.invoke({"user_message": user_message, "history": chat_history or [], "mcp_traces": [],
                         "langgraph_steps": [], "rag_sources": [], "rounds": 0, "mode": mode},
                        {"recursion_limit": 25})
    ans = _extract_ai_text(out.get("answer", ""))
    if not ans:
        ans = "No se pudo sintetizar una respuesta con los datos actuales. Intenta reformular la consulta."
    return {"answer": ans, "model_used": out.get("model_used", ""),
            "langgraph_steps": out.get("langgraph_steps", []), "mcp_traces": out.get("mcp_traces", []),
            "rag_sources": out.get("rag_sources", [])}


# ---------------------------------------------------------------- Morning Briefing
TZ = "Europe/Madrid"


def last_sleep_date() -> date | None:
    """Fecha de despertar de la última noche de sueño registrada."""
    with get_conn() as c:
        r = c.execute(f"""SELECT max(((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date)
                          FROM telemetry.sleep_stages""").fetchone()
    return r[0]


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def compute_readiness(target: date) -> dict:
    """Readiness 0-100 determinista: sueño 30 + Deep/REM 20 + RHR 20 + HRV 20 + carga reciente 10."""
    with get_conn() as c:
        sl = c.execute(f"""SELECT sum(extract(epoch FROM stage_end-stage_start)) FILTER (WHERE stage<>'awake')/3600.0,
                   sum(extract(epoch FROM stage_end-stage_start)) FILTER (WHERE stage IN ('deep','rem'))*100.0
                   / nullif(sum(extract(epoch FROM stage_end-stage_start)),0)
                   FROM telemetry.sleep_stages
                   WHERE ((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date = %s""", (target,)).fetchone()
        dm = c.execute("SELECT resting_hr, avg_hrv_ms FROM telemetry.daily_metrics WHERE date=%s", (target,)).fetchone()
        base = c.execute("""SELECT avg(resting_hr), avg(avg_hrv_ms) FROM telemetry.daily_metrics
                            WHERE date < %s AND date >= %s""", (target, target - timedelta(days=14))).fetchone()
        load = c.execute(f"""SELECT coalesce(sum(distance_m)/1000.0,0) FROM telemetry.running_sessions
                             WHERE (started_at AT TIME ZONE '{TZ}')::date BETWEEN %s AND %s""",
                         (target - timedelta(days=2), target)).fetchone()
    hours, dr_pct = float(sl[0] or 0), float(sl[1] or 0)
    rhr, hrv = (dm or (None, None))
    rhr_b, hrv_b = (float(base[0]) if base[0] else None), (float(base[1]) if base[1] else None)
    s_sleep = 30 * _clamp(hours / 8)
    s_dr = 20 * _clamp(dr_pct / 45)
    s_rhr = 20 * (_clamp(1 - max(float(rhr) - rhr_b, 0) / 6) if rhr and rhr_b else 0.5)
    s_hrv = 20 * (_clamp((float(hrv) / hrv_b - 0.8) / 0.3) if hrv and hrv_b else 0.5)
    km3 = float(load[0])
    s_load = 10 * _clamp(1 - (km3 - 15) / 25)
    score = round(s_sleep + s_dr + s_rhr + s_hrv + s_load)
    return {"score": int(score), "date": target.isoformat(), "sleep_h": round(hours, 2), "deep_rem_pct": round(dr_pct, 1),
            "rhr": rhr, "rhr_baseline_14d": round(rhr_b, 1) if rhr_b else None, "hrv_ms": hrv,
            "hrv_baseline_14d": round(hrv_b, 1) if hrv_b else None, "run_km_last_3d": round(km3, 1),
            "points": {"sueno": round(s_sleep, 1), "deep_rem": round(s_dr, 1), "rhr": round(s_rhr, 1),
                       "hrv": round(s_hrv, 1), "carga": round(s_load, 1)}}


def _latest_data_ts(target: date):
    with get_conn() as c:
        return c.execute("""SELECT greatest((SELECT max(updated_at) FROM telemetry.sleep_stages),
                                            (SELECT max(updated_at) FROM telemetry.daily_metrics),
                                            (SELECT max(updated_at) FROM telemetry.running_sessions))""").fetchone()[0]


def get_briefing(target: date) -> dict | None:
    ensure_briefings_table()
    with get_conn() as c:
        r = c.execute("SELECT date, readiness_score, summary_md, mcp_traces, rag_sources, created_at "
                      "FROM telemetry.daily_briefings WHERE date=%s", (target,)).fetchone()
    if not r:
        return None
    return {"date": r[0].isoformat(), "readiness_score": r[1], "summary_md": r[2], "mcp_traces": r[3] or [],
            "rag_sources": r[4] or [], "created_at": r[5].isoformat(), "cached": True}


def generate_morning_briefing(target_date: str | None = None, force: bool = False) -> dict:
    """Genera (o reutiliza) el Morning Briefing de la última noche registrada.

    Si ya existe y no han llegado datos más nuevos que el briefing (ni force=True), devuelve el guardado.
    Si no, ejecuta el grafo LangGraph (modo 'briefing': sueño, RHR/HRV, carga 7d, nutrición, RAG) y lo guarda en
    telemetry.daily_briefings."""
    target = date.fromisoformat(target_date) if target_date else last_sleep_date()
    if target is None:
        raise RuntimeError("No hay datos de sueño para generar el briefing")
    existing = get_briefing(target)
    if existing and not force:
        newest = _latest_data_ts(target)
        if newest is None or newest <= datetime.fromisoformat(existing["created_at"]):
            return existing
    ready = compute_readiness(target)
    msg = (f"Genera el Morning Briefing para el día {target.isoformat()} (despertar tras la última noche registrada).\n"
           f"Readiness Score ya calculado (úsalo tal cual): {json.dumps(ready, ensure_ascii=False)}\n"
           "Analiza sueño de anoche, RHR/HRV, carga de running de los últimos 7 días, nutrición reciente y evidencia RAG.")
    r = run_health_agent(msg, None, mode="briefing")
    traces = [{k: v for k, v in t.items() if k != "raw_output"} for t in r["mcp_traces"]]
    rag = [{**s, "content": s["content"][:300]} for s in r["rag_sources"]]
    from psycopg.types.json import Jsonb
    with get_conn() as c:
        c.execute("""INSERT INTO telemetry.daily_briefings (date, readiness_score, summary_md, mcp_traces, rag_sources, created_at)
                     VALUES (%s,%s,%s,%s,%s, now())
                     ON CONFLICT (date) DO UPDATE SET readiness_score=EXCLUDED.readiness_score, summary_md=EXCLUDED.summary_md,
                       mcp_traces=EXCLUDED.mcp_traces, rag_sources=EXCLUDED.rag_sources, created_at=now()""",
                  (target, ready["score"], r["answer"], Jsonb(traces), Jsonb(rag)))
    return get_briefing(target) | {"cached": False, "readiness": ready, "model_used": r["model_used"]}
