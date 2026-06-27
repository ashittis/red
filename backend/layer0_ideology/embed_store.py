"""Layer 0 Step 5 — get extracted positions into ChromaDB, in BOTH collections
(English via OpenAI, multilingual via local e5). Idempotent: upsert on
deterministic ids so re-running updates instead of duplicating.
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.common.config import ROOT, settings
from backend.common.llm_clients import embed_english, embed_multilingual
from .schema import PositionStatement


def get_chroma_client():
    import chromadb

    persist = str(ROOT / settings()["vector_store"]["persist_path"])
    return chromadb.PersistentClient(path=persist)


def get_collections(client):
    """get_or_create (not create) both collections so re-running is safe."""
    vs = settings()["vector_store"]
    meta = {"hnsw:space": vs["distance"]}
    en = client.get_or_create_collection(vs["collection_english"], metadata=meta)
    multi = client.get_or_create_collection(vs["collection_multilingual"], metadata=meta)
    return en, multi


def load_extracted_file(path: str | Path) -> list[PositionStatement]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [PositionStatement.from_metadata_dict(d) for d in data]


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i : i + n]


def embed_and_store(statements: list[PositionStatement], batch_size: int = 50) -> int:
    """Batch-embed and upsert into both collections. Returns count stored."""
    if not statements:
        return 0
    client = get_chroma_client()
    en_col, multi_col = get_collections(client)

    stored = 0
    for batch in _chunks(statements, batch_size):
        ids = [s.id for s in batch]
        docs = [s.position for s in batch]
        metas = [s.to_metadata_dict() for s in batch]
        texts = [s.to_embedding_text() for s in batch]

        en_col.upsert(ids=ids, embeddings=embed_english(texts), documents=docs, metadatas=metas)
        multi_col.upsert(
            ids=ids, embeddings=embed_multilingual(texts, is_query=False),
            documents=docs, metadatas=metas,
        )
        stored += len(batch)
    return stored


def embed_file(extracted_path: str | Path, batch_size: int = 50) -> int:
    """Convenience: load one extracted JSON file, embed + store it, return count."""
    return embed_and_store(load_extracted_file(extracted_path), batch_size=batch_size)


def collection_counts() -> dict[str, int]:
    en_col, multi_col = get_collections(get_chroma_client())
    return {"english": en_col.count(), "multilingual": multi_col.count()}
