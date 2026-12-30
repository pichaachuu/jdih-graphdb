from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.db import get_db
from app.routers.ingest import router as ingest_router
from app.queries import (
    QUERY_STATUS_PERATURAN,
    QUERY_RIWAYAT_PERATURAN,
    QUERY_DASAR_HUKUM,
    QUERY_ANALISIS_DAMPAK,
    QUERY_DETEKSI_KEJANGGALAN,
    QUERY_PALING_BERPENGARUH,
    QUERY_PERATURAN_BY_TOPIK,
    QUERY_LIST_PERATURAN,
    QUERY_GRAPH_DATA,
    QUERY_LIST_TOPIK,
)

app = FastAPI(
    title="JDIH Knowledge Graph API — Ketenagakerjaan",
    description="REST API berbasis ArangoDB untuk penelusuran status dinamis, riwayat, dasar hukum, dampak pencabutan, dan deteksi kejanggalan peraturan ketenagakerjaan.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest_router)

def _ensure_peraturan_exists(db, key: str):
    if not db.collection("peraturan").has(key):
        raise HTTPException(
            status_code=404,
            detail=f"Peraturan dengan _key '{key}' tidak ditemukan.",
        )

@app.get("/", tags=["System"])
def root():
    return {
        "message": "JDIH Knowledge Graph API — Ketenagakerjaan",
        "docs": "/docs",
        "health": "/health",
        "ui": "/ui",
    }


@app.get("/health", tags=["System"])
def health_check():
    db = get_db()
    return {
        "status": "ok",
        "database": db.name,
        "total_peraturan": db.collection("peraturan").count(),
    }


@app.get("/peraturan/{key}/status", tags=["Peraturan"])
def get_status_peraturan(key: str):
    db = get_db()
    _ensure_peraturan_exists(db, key)
    result = list(db.aql.execute(QUERY_STATUS_PERATURAN, bind_vars={"key": key}))
    return result[0]


@app.get("/peraturan/{key}/riwayat", tags=["Peraturan"])
def get_riwayat_peraturan(key: str):
    db = get_db()
    _ensure_peraturan_exists(db, key)
    result = list(db.aql.execute(QUERY_RIWAYAT_PERATURAN, bind_vars={"key": key}))
    return result[0]


@app.get("/peraturan/{key}/dasar-hukum", tags=["Peraturan"])
def get_dasar_hukum(key: str):
    db = get_db()
    _ensure_peraturan_exists(db, key)
    results = list(db.aql.execute(QUERY_DASAR_HUKUM, bind_vars={"key": key}))
    return {"peraturan": key, "total": len(results), "dasar_hukum": results}


@app.get("/peraturan/{key}/dampak", tags=["Peraturan"])
def get_analisis_dampak(key: str):
    db = get_db()
    _ensure_peraturan_exists(db, key)
    results = list(db.aql.execute(QUERY_ANALISIS_DAMPAK, bind_vars={"key": key}))
    return {"peraturan": key, "total_terdampak": len(results), "terdampak": results}


@app.get("/analisis/kejanggalan", tags=["Analisis"])
def get_kejanggalan():
    db = get_db()
    results = list(db.aql.execute(QUERY_DETEKSI_KEJANGGALAN))
    return {"total_kejanggalan": len(results), "kejanggalan": results}


@app.get("/analisis/berpengaruh", tags=["Analisis"])
def get_paling_berpengaruh(limit: int = Query(default=5, ge=1, le=50)):
    db = get_db()
    results = list(db.aql.execute(QUERY_PALING_BERPENGARUH, bind_vars={"limit": limit}))
    return {"limit": limit, "peraturan": results}


@app.get("/topik", tags=["Topik"])
def list_topik():
    db = get_db()
    results = list(db.aql.execute(QUERY_LIST_TOPIK))
    return {"total": len(results), "topik": results}


@app.get("/topik/{topik}/peraturan", tags=["Topik"])
def get_peraturan_by_topik(topik: str):
    db = get_db()
    if not db.collection("topik").has(topik):
        raise HTTPException(
            status_code=404,
            detail=f"Topik dengan _key '{topik}' tidak ditemukan.",
        )
    results = list(db.aql.execute(QUERY_PERATURAN_BY_TOPIK, bind_vars={"topik": topik}))
    return {"topik": topik, "total": len(results), "peraturan": results}

@app.get("/peraturan", tags=["Peraturan"])
def list_peraturan(
    q: str = Query(default="", description="Kata kunci judul atau _key peraturan"),
    jenis: str = Query(default="", description="Filter jenis: UUD, UU, Perppu, PP, Perpres, Permenaker"),
):
    db = get_db()
    results = list(
        db.aql.execute(QUERY_LIST_PERATURAN, bind_vars={"q": q, "jenis": jenis})
    )
    return {"total": len(results), "peraturan": results}


@app.get("/graph", tags=["Graph"])
def get_graph_data(
    include_meta: bool = Query(
        default=True,
        description="False jika hanya ingin menampilkan node peraturan dan relasi antar-peraturan",
    ),
    include_chunks: bool = Query(
        default=False,
        description="True untuk ikut menampilkan node chunk (pasal) dan edge struktural memiliki_chunk",
    ),
):
    db = get_db()
    if not db.has_collection("chunk"):
        db.create_collection("chunk", edge=False)
    if not db.has_collection("memiliki_chunk"):
        db.create_collection("memiliki_chunk", edge=True)
    result = list(
        db.aql.execute(
            QUERY_GRAPH_DATA,
            bind_vars={"include_meta": include_meta, "include_chunks": include_chunks},
        )
    )[0]
    return {
        "total_nodes": len(result["nodes"]),
        "total_edges": len(result["edges"]),
        "nodes": result["nodes"],
        "edges": result["edges"],
    }


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
app.mount(
    "/ui",
    StaticFiles(directory=str(FRONTEND_DIST), html=True, check_dir=False),
    name="ui",
)


