import os
from arango import ArangoClient
from dotenv import load_dotenv

load_dotenv()

ARANGO_URL = os.getenv("ARANGO_URL", "http://localhost:8529")
ARANGO_DB = os.getenv("ARANGO_DB", "jdih_ketenagakerjaan")
ARANGO_ROOT_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD")

VERTEX_COLLECTIONS = ["peraturan", "instansi", "topik", "chunk"]
EDGE_COLLECTIONS = [
    "mengubah",
    "mencabut",
    "menetapkan",
    "dasar_hukum",
    "diterbitkan_oleh",
    "membahas",
    "memiliki_chunk",
]

GRAPH_NAME = "jdih_graph"
EDGE_DEFINITIONS = [
    {
        "edge_collection": "mengubah",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["peraturan"],
    },
    {
        "edge_collection": "mencabut",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["peraturan"],
    },
    {
        "edge_collection": "menetapkan",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["peraturan"],
    },
    {
        "edge_collection": "dasar_hukum",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["peraturan"],
    },
    {
        "edge_collection": "diterbitkan_oleh",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["instansi"],
    },
    {
        "edge_collection": "membahas",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["topik"],
    },
    {
        "edge_collection": "memiliki_chunk",
        "from_vertex_collections": ["peraturan"],
        "to_vertex_collections": ["chunk"],
    },
]


def main():
    if not ARANGO_ROOT_PASSWORD:
        raise ValueError("ARANGO_ROOT_PASSWORD belum di-set di .env")

    client = ArangoClient(hosts=ARANGO_URL)
    sys_db = client.db("_system", username="root", password=ARANGO_ROOT_PASSWORD)

    if not sys_db.has_database(ARANGO_DB):
        sys_db.create_database(ARANGO_DB)
        print(f"[+] Database '{ARANGO_DB}' dibuat.")
    else:
        print(f"[=] Database '{ARANGO_DB}' sudah ada.")

    db = client.db(ARANGO_DB, username="root", password=ARANGO_ROOT_PASSWORD)

    for col in VERTEX_COLLECTIONS:
        if not db.has_collection(col):
            db.create_collection(col, edge=False)
            print(f"[+] Vertex collection '{col}' dibuat.")

    if not db.has_collection("ingestion_drafts"):
        db.create_collection("ingestion_drafts", edge=False)
        print("[+] Collection staging 'ingestion_drafts' dibuat.")

    for col in EDGE_COLLECTIONS:
        if not db.has_collection(col):
            db.create_collection(col, edge=True)
            print(f"[+] Edge collection '{col}' dibuat.")

    if not db.has_graph(GRAPH_NAME):
        db.create_graph(GRAPH_NAME, edge_definitions=EDGE_DEFINITIONS)
        print(f"[+] Named graph '{GRAPH_NAME}' dibuat.")
    else:
        g = db.graph(GRAPH_NAME)
        existing_ed = {ed["edge_collection"] for ed in g.edge_definitions()}
        for ed in EDGE_DEFINITIONS:
            if ed["edge_collection"] not in existing_ed:
                g.create_edge_definition(**ed)
                print(f"[+] Edge definition '{ed['edge_collection']}' ditambahkan ke '{GRAPH_NAME}'.")
        print(f"[=] Named graph '{GRAPH_NAME}' siap.")

    peraturan_col = db.collection("peraturan")
    peraturan_col.add_index({"type": "persistent", "fields": ["jenis", "tahun"]})
    peraturan_col.add_index({"type": "persistent", "fields": ["tingkat_hierarki"]})
    peraturan_col.add_index({"type": "persistent", "fields": ["judul"]})
    print("[+] Index pada collection 'peraturan' siap.")


if __name__ == "__main__":
    main()
