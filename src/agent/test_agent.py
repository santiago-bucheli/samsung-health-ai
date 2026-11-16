"""Prueba E2E del agente: exige herramientas SQL + RAG, trazas MCP y fuentes pgvector."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from health_agent import run_health_agent  # noqa: E402

Q = ("Cruza mi sueño profundo y mi FC en reposo con mi cadencia y VO2max de las últimas semanas, "
     "y dime qué dice la evidencia científica sobre mi recuperación.")
r = run_health_agent(Q)
print("MODELO:", r["model_used"])
print("PASOS LANGGRAPH:")
for s in r["langgraph_steps"]:
    print("  -", s)
print("TRAZAS MCP:")
for t in r["mcp_traces"]:
    print(f"  - {t['tool_name']} args={json.dumps(t['args'], ensure_ascii=False)} {t['latency_ms']} ms error={t['is_error']}")
print("FUENTES RAG:")
for s in r["rag_sources"]:
    print(f"  - {s['source']}#{s['chunk_index']} sim={s['similarity']}")
print("\nRESPUESTA:\n", r["answer"])
tools = {t["tool_name"] for t in r["mcp_traces"]}
assert "search_scientific_knowledge" in tools and tools - {"search_scientific_knowledge"}, tools
assert not any(t["is_error"] for t in r["mcp_traces"]) and r["rag_sources"] and len(r["answer"]) > 200
print("\nOK: agente E2E verificado")
