import json
import os
import sys
from pathlib import Path
from arango import ArangoClient
from dotenv import load_dotenv

# Supaya bisa import dari folder app/
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.queries import (
    QUERY_STATUS_PERATURAN,
    QUERY_RIWAYAT_PERATURAN,
    QUERY_DASAR_HUKUM,
    QUERY_ANALISIS_DAMPAK,
    QUERY_DETEKSI_KEJANGGALAN,
    QUERY_PALING_BERPENGARUH,
    QUERY_PERATURAN_BY_TOPIK,
)

load_dotenv()

ARANGO_URL = os.getenv("ARANGO_URL", "http://localhost:8529")
ARANGO_DB = os.getenv("ARANGO_DB", "jdih_ketenagakerjaan")
ARANGO_ROOT_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD")


def run_query(db, title: str, aql: str, bind_vars: dict | None = None):
    print(f"\n{'=' * 65}")
    print(f" {title}")
    print(f"{'=' * 65}")
    cursor = db.aql.execute(aql, bind_vars=bind_vars or {})
    results = list(cursor)
    print(f"Total hasil: {len(results)}")
    print(json.dumps(results, indent=2, ensure_ascii=False))


def main():
    client = ArangoClient(hosts=ARANGO_URL)
    db = client.db(ARANGO_DB, username="root", password=ARANGO_ROOT_PASSWORD)

    run_query(db, "1. STATUS DINAMIS: uu-11-2020 (harus dicabut)", QUERY_STATUS_PERATURAN, {"key": "uu-11-2020"})
    run_query(db, "1b. STATUS DINAMIS: uu-13-2003 (harus diubah)", QUERY_STATUS_PERATURAN, {"key": "uu-13-2003"})
    run_query(db, "2. RIWAYAT PERUBAHAN: uu-13-2003", QUERY_RIWAYAT_PERATURAN, {"key": "uu-13-2003"})
    run_query(db, "3. TELUSUR DASAR HUKUM: permenaker-8-2021 -> UUD 1945", QUERY_DASAR_HUKUM, {"key": "permenaker-8-2021"})
    run_query(db, "4. ANALISIS DAMPAK: uu-13-2003", QUERY_ANALISIS_DAMPAK, {"key": "uu-13-2003"})
    run_query(db, "5. DETEKSI KEJANGGALAN (Aktif tapi induk dicabut)", QUERY_DETEKSI_KEJANGGALAN)
    run_query(db, "6. TOP 5 PERATURAN PALING BERPENGARUH", QUERY_PALING_BERPENGARUH, {"limit": 5})
    run_query(db, "7. PERATURAN TOPIK 'upah' + INSTANSI & STATUS", QUERY_PERATURAN_BY_TOPIK, {"topik": "upah"})


if __name__ == "__main__":
    main()
