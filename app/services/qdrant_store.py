import os
import uuid
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.services.embedder import EMBEDDING_DIM

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "jdih_chunks")


def get_qdrant_client() -> QdrantClient:
    return QdrantClient(url=QDRANT_URL, timeout=10.0, check_compatibility=False)


def ensure_collection(client: QdrantClient | None = None) -> None:
    qc = client or get_qdrant_client()
    existing = [c.name for c in qc.get_collections().collections]
    if QDRANT_COLLECTION not in existing:
        qc.create_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )


def check_qdrant_health() -> dict:
    try:
        qc = get_qdrant_client()
        existing = [c.name for c in qc.get_collections().collections]
        total_chunks = 0
        if QDRANT_COLLECTION in existing:
            info = qc.get_collection(QDRANT_COLLECTION)
            total_chunks = info.points_count or 0
        return {
            "connected": True,
            "url": QDRANT_URL,
            "collection": QDRANT_COLLECTION,
            "total_chunks": total_chunks,
        }
    except Exception as exc:
        return {
            "connected": False,
            "url": QDRANT_URL,
            "collection": QDRANT_COLLECTION,
            "total_chunks": 0,
            "error": str(exc),
        }


def upsert_chunks(
    draft_id: str,
    doc_key: str,
    source_filename: str,
    chunks: list[dict],
    vectors: list[list[float]],
    embed_mode: str,
    verified: bool = False,
) -> int:
    qc = get_qdrant_client()
    ensure_collection(qc)

    points = []
    for chunk, vec in zip(chunks, vectors):
        point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{draft_id}:{chunk['chunk_index']}"))
        points.append(
            PointStruct(
                id=point_id,
                vector=vec,
                payload={
                    "draft_id": draft_id,
                    "doc_key": doc_key,
                    "chunk_index": chunk["chunk_index"],
                    "pasal": chunk["pasal"],
                    "text": chunk["text"],
                    "source_filename": source_filename,
                    "embed_mode": embed_mode,
                    "verified": verified,
                },
            )
        )

    if points:
        qc.upsert(collection_name=QDRANT_COLLECTION, points=points)
    return len(points)


def mark_verified(draft_id: str, doc_key: str) -> None:
    qc = get_qdrant_client()
    ensure_collection(qc)
    qc.set_payload(
        collection_name=QDRANT_COLLECTION,
        payload={"verified": True, "doc_key": doc_key},
        points=Filter(
            must=[FieldCondition(key="draft_id", match=MatchValue(value=draft_id))]
        ),
    )


def delete_by_draft(draft_id: str) -> None:
    qc = get_qdrant_client()
    existing = [c.name for c in qc.get_collections().collections]
    if QDRANT_COLLECTION not in existing:
        return
    qc.delete(
        collection_name=QDRANT_COLLECTION,
        points_selector=FilterSelector(
            filter=Filter(
                must=[FieldCondition(key="draft_id", match=MatchValue(value=draft_id))]
            )
        ),
    )


def search_chunks(
    query_vector: list[float],
    limit: int = 5,
    doc_key: str = "",
) -> list[dict]:
    qc = get_qdrant_client()
    existing = [c.name for c in qc.get_collections().collections]
    if QDRANT_COLLECTION not in existing:
        return []

    query_filter = None
    if doc_key:
        query_filter = Filter(
            must=[FieldCondition(key="doc_key", match=MatchValue(value=doc_key))]
        )

    response = qc.query_points(
        collection_name=QDRANT_COLLECTION,
        query=query_vector,
        query_filter=query_filter,
        limit=limit,
        with_payload=True,
    )

    results = []
    for hit in response.points:
        payload = hit.payload or {}
        results.append(
            {
                "score": round(float(hit.score), 4),
                "doc_key": payload.get("doc_key", ""),
                "pasal": payload.get("pasal", ""),
                "chunk_index": payload.get("chunk_index", 0),
                "text": payload.get("text", ""),
                "source_filename": payload.get("source_filename", ""),
                "verified": bool(payload.get("verified", False)),
                "embed_mode": payload.get("embed_mode", "fallback"),
            }
        )
    return results
