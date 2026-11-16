"""Ingesta RAG: lee .pdf/.md/.txt de data/knowledge_base/, trocea, vectoriza e inserta en pgvector.
Idempotente: por cada archivo fuente borra sus chunks y los reinserta en una sola transacción."""
import json
import sys
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, active_model, embed, get_conn, vec_literal  # noqa: E402

KB_DIR = ROOT / "data" / "knowledge_base"
CHUNK_SIZE, OVERLAP = 800, 150
SUPPORTED = {".pdf", ".md", ".txt"}


def read_file(p: Path) -> str:
    if p.suffix.lower() == ".pdf":
        return "\n\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    return p.read_text(encoding="utf-8")


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> list[str]:
    """Troceo semántico: ventanas de ~size caracteres cortadas en límite de párrafo/frase, con solapamiento."""
    text = "\n".join(l.rstrip() for l in text.splitlines()).strip()
    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > size * 0.5:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def ingest(only: list[Path] | None = None) -> dict:
    """Vectoriza todos los documentos de la KB, o solo los de `only` (usado por el watcher)."""
    files = sorted(only) if only else sorted(p for p in KB_DIR.iterdir() if p.suffix.lower() in SUPPORTED)
    if not files:
        raise SystemExit(f"No hay documentos en {KB_DIR}")
    summary = {}
    with get_conn() as conn:
        for f in files:
            chunks = chunk_text(read_file(f))
            vectors = embed(chunks, "RETRIEVAL_DOCUMENT")
            with conn.transaction():
                conn.execute("DELETE FROM knowledge.scientific_chunks WHERE source=%s", (f.name,))
                for i, (c, v) in enumerate(zip(chunks, vectors)):
                    conn.execute(
                        """INSERT INTO knowledge.scientific_chunks
                           (source, title, chunk_index, content, metadata, embedding)
                           VALUES (%s,%s,%s,%s,%s,%s::vector)
                           ON CONFLICT (source, chunk_index) DO UPDATE SET
                             content=EXCLUDED.content, metadata=EXCLUDED.metadata, embedding=EXCLUDED.embedding""",
                        (f.name, f.stem, i, c, json.dumps({"chars": len(c), "model": active_model()}), vec_literal(v)),
                    )
            summary[f.name] = len(chunks)
            print(f"[RAG] {f.name}: {len(chunks)} chunks (modelo {active_model()})")
        total = conn.execute("SELECT count(*) FROM knowledge.scientific_chunks").fetchone()[0]
    summary["_total_en_bd"] = total
    print(f"[RAG] Total chunks en pgvector: {total}")
    return summary


if __name__ == "__main__":
    ingest()
