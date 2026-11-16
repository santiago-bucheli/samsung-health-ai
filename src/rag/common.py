"""Utilidades compartidas: conexión a PostgreSQL y embeddings Gemini (768 dims)."""
import os
import socket
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

EMBED_DIM = 768
CANDIDATE_MODELS = ["text-embedding-004", "gemini-embedding-001"]
_client = None
_model = None


def resolve_db_host() -> tuple[str, str]:
    """(host, puerto). Dentro de Docker usa POSTGRES_HOST; fuera, o si 'db' no resuelve, cae a localhost:DB_HOST_PORT."""
    host = os.getenv("DB_HOST_OVERRIDE") or os.getenv("POSTGRES_HOST", "localhost")
    try:
        socket.gethostbyname(host)
        if Path("/.dockerenv").exists() or host in ("localhost", "127.0.0.1"):
            return host, os.getenv("POSTGRES_PORT", "5432")
    except OSError:
        pass
    return "localhost", os.getenv("DB_HOST_PORT", "5432")


def db_conninfo() -> str:
    host, port = resolve_db_host()
    return (
        f"host={host} port={port} dbname={os.getenv('POSTGRES_DB', 'health_db')} "
        f"user={os.getenv('POSTGRES_USER', 'health_user')} password={os.getenv('POSTGRES_PASSWORD', 'health_pass')}"
    )


def get_conn() -> psycopg.Connection:
    return psycopg.connect(db_conninfo())


def _get_client() -> genai.Client:
    global _client
    key = os.getenv("GEMINI_API_KEY", "")
    if not key or key.startswith("tu_clave"):
        raise RuntimeError("GEMINI_API_KEY no configurada en .env")
    if _client is None:
        _client = genai.Client(api_key=key)
    return _client


def _embed_with(model: str, texts: list[str], task_type: str) -> list[list[float]]:
    res = _get_client().models.embed_content(
        model=model,
        contents=texts,
        config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM),
    )
    return [e.values for e in res.embeddings]


def embed(texts: list[str], task_type: str) -> list[list[float]]:
    """Vectoriza textos; detecta automáticamente text-embedding-004 o gemini-embedding-001."""
    global _model
    if _model is None:
        errors = []
        for m in CANDIDATE_MODELS:
            try:
                out = _embed_with(m, texts[:1], task_type)
                assert len(out[0]) == EMBED_DIM
                _model = m
                break
            except RuntimeError:
                raise
            except Exception as e:  # modelo no disponible para esta API/clave
                errors.append(f"{m}: {str(e)[:150]}")
        if _model is None:
            raise RuntimeError("Ningún modelo de embeddings disponible: " + " | ".join(errors))
    out = []
    for i in range(0, len(texts), 50):
        out.extend(_embed_with(_model, texts[i:i + 50], task_type))
    return out


def active_model() -> str | None:
    return _model


def vec_literal(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7f}" for x in v) + "]"


BRIEFINGS_DDL = """CREATE TABLE IF NOT EXISTS telemetry.daily_briefings (
    date DATE PRIMARY KEY, readiness_score INT, summary_md TEXT, mcp_traces JSONB, rag_sources JSONB,
    created_at TIMESTAMPTZ DEFAULT now())"""


def ensure_briefings_table() -> None:
    with get_conn() as c:
        c.execute(BRIEFINGS_DDL)
