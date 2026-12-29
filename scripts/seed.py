import json
import os
import sys
from pathlib import Path
from arango import ArangoClient
from dotenv import load_dotenv

from validate import validate_data

load_dotenv()

ARANGO_URL = os.getenv("ARANGO_URL", "http://localhost:8529")
ARANGO_DB = os.getenv("ARANGO_DB", "jdih_ketenagakerjaan")
ARANGO_ROOT_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD")
DATA_PATH = Path("data/jdih_data.json")


def main():
    with DATA_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    errors = validate_data(data)
    if errors:
        print("[GAGAL] Perbaiki error validasi dulu sebelum seed:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    client = ArangoClient(hosts=ARANGO_URL)
    db = client.db(ARANGO_DB, username="root", password=ARANGO_ROOT_PASSWORD)

    for col_name in ("instansi", "topik", "peraturan"):
        col = db.collection(col_name)
        for doc in data.get(col_name, []):
            col.insert(doc, overwrite_mode="replace")
        print(f"[OK] {col_name}: total di DB = {col.count()}")

    for edge_name, edges in data.get("edges", {}).items():
        col = db.collection(edge_name)
        for edge in edges:
            col.insert(edge, overwrite_mode="replace")
        print(f"[OK] {edge_name}: total di DB = {col.count()}")


if __name__ == "__main__":
    main()
