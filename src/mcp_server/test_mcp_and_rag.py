"""Auditoría E2E: ingesta RAG + invocación de las 5 herramientas MCP vía stdio (cliente MCP real)."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "rag"))
from ingest_knowledge import ingest  # noqa: E402

QUERY = "¿Cómo influye el sueño profundo y la suplementación con creatina/colina en el VO2max y la recuperación?"
CALLS = [
    ("get_running_analytics", {"days": 30}),
    ("get_sleep_and_recovery", {"days": 14}),
    ("get_sleep_to_running_correlation", {"days": 30}),
    ("get_and_log_nutrition", {"days": 14, "new_entry_date": "2026-11-13", "calories": 2600, "protein_g": 140.0,
                                "carbs_g": 330.0, "fat_g": 80.0,
                                "supplements_notes": "Creatina monohidrato 5 g, lecitina de soja 8 g, avena con arándanos"}),
    ("search_scientific_knowledge", {"query": QUERY, "top_k": 4}),
]


async def main() -> None:
    print("=== 1) Ingesta RAG ===")
    ingest()
    print("\n=== 2) Herramientas MCP (stdio) ===")
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = [t.name for t in (await s.list_tools()).tools]
            print("Tools:", tools)
            assert len(tools) == 5, tools
            for name, args in CALLS:
                res = await s.call_tool(name, args)
                assert not res.isError, (name, res.content)
                text = res.content[0].text
                print(f"\n--- {name} ---\n{text[:1800]}{'…' if len(text) > 1800 else ''}")
                json.loads(text)
    print("\nOK: 5/5 herramientas respondieron sin errores")


asyncio.run(main())
