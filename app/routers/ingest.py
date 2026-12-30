from datetime import datetime, timezone
import hashlib
import uuid
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.db import get_db
from app.queries import QUERY_CHUNKS_BY_PERATURAN, QUERY_STATUS_PERATURAN
from app.services.chunker import extract_text_from_pdf, hybrid_pasal_semantic_chunk
from app.services.embedder import embed_texts, is_openai_configured
from app.services.extractor import (
    CandidatePeraturan,
    CandidateRelation,
    TOPIK_KEYWORDS,
    extract_graph_candidates,
)
from app.services.qdrant_store import (
    check_qdrant_health,
    delete_by_draft,
    mark_verified,
    search_chunks,
    upsert_chunks,
)

router = APIRouter()

VALID_EDGE_TYPES = {
    "mengubah",
    "mencabut",
    "menetapkan",
    "dasar_hukum",
    "diterbitkan_oleh",
    "membahas",
}


class CommitDraftPayload(BaseModel):
    peraturan: CandidatePeraturan
    instansi_key: str = "pemerintah-pusat"
    instansi_nama: str = "Pemerintah Pusat"
    topik_keys: list[str] = Field(default_factory=list)
    relations: list[CandidateRelation] = Field(default_factory=list)


def _ensure_drafts_collection(db):
    if not db.has_collection("ingestion_drafts"):
        db.create_collection("ingestion_drafts", edge=False)
    return db.collection("ingestion_drafts")


def _ensure_chunk_collections(db):
    if not db.has_collection("chunk"):
        db.create_collection("chunk", edge=False)
    if not db.has_collection("memiliki_chunk"):
        db.create_collection("memiliki_chunk", edge=True)
    return db.collection("chunk"), db.collection("memiliki_chunk")


def _get_existing_keys(db) -> dict[str, list[str]]:
    return {
        "peraturan": [d["_key"] for d in db.collection("peraturan").all()],
        "instansi": [d["_key"] for d in db.collection("instansi").all()],
        "topik": [d["_key"] for d in db.collection("topik").all()],
    }


def _ensure_vertex_exists(db, vertex_id: str):
    """Pastikan vertex tujuan ada di ArangoDB agar tidak terjadi dangling edge saat commit."""
    if "/" not in vertex_id:
        return
    col_name, key = vertex_id.split("/", 1)
    if col_name not in ("peraturan", "instansi", "topik"):
        return
    col = db.collection(col_name)
    if col.has(key):
        return
    if col_name == "instansi":
        col.insert({"_key": key, "nama": key.replace("-", " ").title()}, overwrite_mode="replace")
    elif col_name == "topik":
        nama = TOPIK_KEYWORDS.get(key, (key.replace("-", " ").title(), []))[0]
        col.insert({"_key": key, "nama": nama}, overwrite_mode="replace")
    elif col_name == "peraturan":
        parts = key.split("-")
        jenis = parts[0].upper() if parts else "UU"
        nomor = parts[1] if len(parts) > 2 else "-"
        tahun = int(parts[-1]) if parts and parts[-1].isdigit() else 2000
        col.insert(
            {
                "_key": key,
                "jenis": jenis,
                "nomor": nomor,
                "tahun": tahun,
                "judul": key.replace("-", " ").upper(),
                "tanggal_berlaku": "",
                "tingkat_hierarki": 2,
                "url_sumber": "",
            },
            overwrite_mode="replace",
        )


@router.get("/ingest/status", tags=["Ingestion"])
def get_ingest_status():
    db = get_db()
    drafts_col = _ensure_drafts_collection(db)
    pending = sum(1 for d in drafts_col.all() if d.get("status") == "pending_review")
    openai_ok = is_openai_configured()
    return {
        "openai_configured": openai_ok,
        "mode": "openai" if openai_ok else "fallback",
        "qdrant": check_qdrant_health(),
        "pending_drafts": pending,
    }


@router.post("/ingest/upload", tags=["Ingestion"])
async def upload_and_extract_pdf(
    file: UploadFile = File(...),
    url_sumber: str = Form(default=""),
):
    filename = file.filename or "dokumen.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Hanya file PDF (.pdf) yang didukung.")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="File PDF kosong.")

    try:
        full_text = extract_text_from_pdf(pdf_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal membaca PDF: {exc}")

    if not full_text.strip():
        raise HTTPException(
            status_code=400,
            detail="PDF tidak memiliki teks yang bisa diekstrak (kemungkinan hasil scan gambar tanpa OCR).",
        )

    chunks = hybrid_pasal_semantic_chunk(full_text)
    vectors, embed_mode = embed_texts([c["text"] for c in chunks])

    db = get_db()
    existing_keys = _get_existing_keys(db)
    extraction = extract_graph_candidates(
        full_text=full_text,
        chunks=chunks,
        filename=filename,
        existing_keys=existing_keys,
        url_sumber=url_sumber,
    )

    draft_id = f"draft-{uuid.uuid4().hex[:10]}"

    try:
        stored_count = upsert_chunks(
            draft_id=draft_id,
            doc_key=extraction.peraturan.key,
            source_filename=filename,
            chunks=chunks,
            vectors=vectors,
            embed_mode=embed_mode,
            verified=False,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal menyimpan chunk ke Qdrant ({exc}). Pastikan 'docker compose up -d' sudah dijalankan.",
        )

    draft_chunks = [
        {
            "chunk_index": c["chunk_index"],
            "pasal": c["pasal"],
            "text": c["text"],
            "content_hash": hashlib.sha256(c["text"].encode("utf-8")).hexdigest()[:16],
            "qdrant_point_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{draft_id}:{c['chunk_index']}")),
        }
        for c in chunks
    ]

    draft_doc = {
        "_key": draft_id,
        "draft_id": draft_id,
        "status": "pending_review",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_filename": filename,
        "total_chars": len(full_text),
        "total_chunks": stored_count,
        "embed_mode": embed_mode,
        "extract_mode": extraction.mode,
        "chunks": draft_chunks,
        "chunks_preview": [
            {
                "chunk_index": c["chunk_index"],
                "pasal": c["pasal"],
                "text": c["text"][:320],
            }
            for c in chunks[:6]
        ],
        "extraction": extraction.model_dump(),
    }

    drafts_col = _ensure_drafts_collection(db)
    drafts_col.insert(draft_doc, overwrite_mode="replace")

    return draft_doc


@router.get("/ingest/drafts", tags=["Ingestion"])
def list_drafts(status: str = Query(default="", description="Filter status: pending_review atau approved")):
    db = get_db()
    drafts_col = _ensure_drafts_collection(db)
    items = list(drafts_col.all())
    if status:
        items = [d for d in items if d.get("status") == status]
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return {"total": len(items), "drafts": items}


@router.get("/ingest/drafts/{draft_id}", tags=["Ingestion"])
def get_draft(draft_id: str):
    db = get_db()
    drafts_col = _ensure_drafts_collection(db)
    if not drafts_col.has(draft_id):
        raise HTTPException(status_code=404, detail=f"Draft '{draft_id}' tidak ditemukan.")
    return drafts_col.get(draft_id)


@router.post("/ingest/drafts/{draft_id}/commit", tags=["Ingestion"])
def commit_draft_to_graph(draft_id: str, payload: CommitDraftPayload):
    db = get_db()
    drafts_col = _ensure_drafts_collection(db)
    if not drafts_col.has(draft_id):
        raise HTTPException(status_code=404, detail=f"Draft '{draft_id}' tidak ditemukan.")

    p = payload.peraturan
    peraturan_doc = {
        "_key": p.key,
        "jenis": p.jenis,
        "nomor": p.nomor,
        "tahun": p.tahun,
        "judul": p.judul,
        "tanggal_berlaku": p.tanggal_berlaku,
        "tingkat_hierarki": p.tingkat_hierarki,
        "url_sumber": p.url_sumber,
    }
    db.collection("peraturan").insert(peraturan_doc, overwrite_mode="replace")

    if payload.instansi_key:
        db.collection("instansi").insert(
            {"_key": payload.instansi_key, "nama": payload.instansi_nama or payload.instansi_key},
            overwrite_mode="replace",
        )

    for tkey in payload.topik_keys:
        if tkey and not db.collection("topik").has(tkey):
            nama = TOPIK_KEYWORDS.get(tkey, (tkey.replace("-", " ").title(), []))[0]
            db.collection("topik").insert({"_key": tkey, "nama": nama}, overwrite_mode="replace")

    committed_edges = 0
    for rel in payload.relations:
        if not rel.approved:
            continue
        if rel.edge_type not in VALID_EDGE_TYPES:
            continue
        if not rel.from_id or not rel.to_id or rel.from_id == rel.to_id:
            continue

        _ensure_vertex_exists(db, rel.from_id)
        _ensure_vertex_exists(db, rel.to_id)

        from_key = rel.from_id.split("/", 1)[-1]
        to_key = rel.to_id.split("/", 1)[-1]
        edge_doc = {
            "_key": f"{from_key}__{to_key}",
            "_from": rel.from_id,
            "_to": rel.to_id,
            "verification_status": "verified",
        }
        if rel.edge_type == "mengubah":
            edge_doc["pasal"] = rel.detail or "Ketentuan diubah"
            edge_doc["tanggal_berlaku"] = rel.tanggal_berlaku or p.tanggal_berlaku
        elif rel.edge_type == "mencabut":
            edge_doc["cakupan"] = rel.detail if rel.detail in ("seluruhnya", "sebagian") else "seluruhnya"
            edge_doc["tanggal_berlaku"] = rel.tanggal_berlaku or p.tanggal_berlaku
        elif rel.edge_type == "menetapkan":
            edge_doc["tanggal_berlaku"] = rel.tanggal_berlaku or p.tanggal_berlaku
        elif rel.edge_type == "dasar_hukum":
            edge_doc["pasal_dirujuk"] = rel.detail or "Bagian Mengingat"

        db.collection(rel.edge_type).insert(edge_doc, overwrite_mode="replace")
        committed_edges += 1

    # Simpan node chunk & edge struktural memiliki_chunk secara otomatis (fakta sistem)
    draft = drafts_col.get(draft_id)
    chunk_col, memiliki_chunk_col = _ensure_chunk_collections(db)
    committed_chunks = 0
    for c in draft.get("chunks", []):
        chunk_key = f"{p.key}__chunk-{c['chunk_index']}"
        chunk_col.insert(
            {
                "_key": chunk_key,
                "peraturan_key": p.key,
                "chunk_index": c["chunk_index"],
                "pasal": c["pasal"],
                "text": c["text"],
                "content_hash": c.get("content_hash", ""),
                "qdrant_point_id": c.get("qdrant_point_id", ""),
                "source_filename": draft.get("source_filename", ""),
            },
            overwrite_mode="replace",
        )
        memiliki_chunk_col.insert(
            {
                "_key": chunk_key,
                "_from": f"peraturan/{p.key}",
                "_to": f"chunk/{chunk_key}",
            },
            overwrite_mode="replace",
        )
        committed_chunks += 1

    try:
        mark_verified(draft_id=draft_id, doc_key=p.key)
    except Exception:
        pass

    draft["status"] = "approved"
    draft["committed_at"] = datetime.now(timezone.utc).isoformat()
    draft["extraction"] = payload.model_dump()
    drafts_col.update(draft)

    return {
        "status": "approved",
        "draft_id": draft_id,
        "committed_peraturan": p.key,
        "committed_edges": committed_edges,
        "committed_chunks": committed_chunks,
    }


@router.delete("/ingest/drafts/{draft_id}", tags=["Ingestion"])
def delete_draft(draft_id: str):
    db = get_db()
    drafts_col = _ensure_drafts_collection(db)
    if not drafts_col.has(draft_id):
        raise HTTPException(status_code=404, detail=f"Draft '{draft_id}' tidak ditemukan.")

    try:
        delete_by_draft(draft_id)
    except Exception:
        pass

    drafts_col.delete(draft_id)
    return {"deleted": True, "draft_id": draft_id}


@router.get("/peraturan/{key}/chunks", tags=["GraphRAG"])
def get_peraturan_chunks(
    key: str,
    pasal: str = Query(default="", description="Filter nomor pasal atau kata kunci teks, misal 'Pasal 26'"),
):
    db = get_db()
    if not db.collection("peraturan").has(key):
        raise HTTPException(
            status_code=404,
            detail=f"Peraturan dengan _key '{key}' tidak ditemukan.",
        )
    _ensure_chunk_collections(db)
    results = list(
        db.aql.execute(QUERY_CHUNKS_BY_PERATURAN, bind_vars={"key": key, "pasal": pasal})
    )
    return {"peraturan": key, "total": len(results), "chunks": results}


@router.get("/chunks/search", tags=["GraphRAG"])
def search_graphrag_chunks(
    q: str = Query(..., min_length=2, description="Pertanyaan atau kata kunci pencarian isi pasal"),
    limit: int = Query(default=5, ge=1, le=20),
    doc_key: str = Query(default="", description="Opsional: filter hanya dalam peraturan _key tertentu"),
):
    vectors, embed_mode = embed_texts([q])
    try:
        hits = search_chunks(query_vector=vectors[0], limit=limit, doc_key=doc_key)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Qdrant tidak dapat diakses ({exc}). Pastikan 'docker compose up -d' berjalan.",
        )

    db = get_db()
    status_cache: dict[str, dict | None] = {}
    enriched = []
    for hit in hits:
        key = hit["doc_key"]
        if key and key not in status_cache:
            if db.collection("peraturan").has(key):
                res = list(db.aql.execute(QUERY_STATUS_PERATURAN, bind_vars={"key": key}))
                status_cache[key] = res[0] if res else None
            else:
                status_cache[key] = None

        reg_info = status_cache.get(key)
        enriched.append(
            {
                **hit,
                "peraturan_status": reg_info["status"] if reg_info else "belum_terverifikasi",
                "peraturan_judul": reg_info["judul"] if reg_info else "",
                "dicabut_oleh": reg_info["dicabut_oleh"] if reg_info else [],
                "diubah_oleh": reg_info["diubah_oleh"] if reg_info else [],
            }
        )

    return {
        "query": q,
        "embed_mode": embed_mode,
        "total": len(enriched),
        "results": enriched,
    }
