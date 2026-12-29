import json
import sys
from pathlib import Path

DATA_PATH = Path("data/jdih_data.json")


def validate_data(data: dict) -> list[str]:
    errors = []

    valid_ids = set()
    for col in ("peraturan", "instansi", "topik"):
        seen_keys = set()
        for item in data.get(col, []):
            key = item.get("_key")
            if not key:
                errors.append(f"[{col}] Ada item tanpa _key: {item}")
                continue
            if key in seen_keys:
                errors.append(f"[{col}] Duplikat _key: {key}")
            seen_keys.add(key)
            valid_ids.add(f"{col}/{key}")

            if col == "peraturan":
                if "status" in item:
                    errors.append(f"[peraturan/{key}] Dilarang menyimpan kolom 'status' manual!")
                if not item.get("url_sumber"):
                    errors.append(f"[peraturan/{key}] url_sumber kosong!")

    total_edges = 0
    for edge_col, edges in data.get("edges", {}).items():
        seen_edge_keys = set()
        for e in edges:
            total_edges += 1
            ekey = e.get("_key")
            src = e.get("_from")
            dst = e.get("_to")

            if not ekey:
                errors.append(f"[{edge_col}] Edge tanpa _key: {src} -> {dst}")
            elif ekey in seen_edge_keys:
                errors.append(f"[{edge_col}] Duplikat _key edge: {ekey}")
            seen_edge_keys.add(ekey)

            if src not in valid_ids:
                errors.append(f"[{edge_col}/{ekey}] Dangling _from: {src} tidak ditemukan.")
            if dst not in valid_ids:
                errors.append(f"[{edge_col}/{ekey}] Dangling _to: {dst} tidak ditemukan.")
            if src == dst:
                errors.append(f"[{edge_col}/{ekey}] Self-loop terdeteksi: {src} -> {dst}")

    print(
        f"Ringkasan: {len(data.get('peraturan', []))} peraturan, "
        f"{len(data.get('instansi', []))} instansi, "
        f"{len(data.get('topik', []))} topik, "
        f"{total_edges} total relasi."
    )
    return errors


def main():
    if not DATA_PATH.exists():
        print(f"File tidak ditemukan: {DATA_PATH}")
        sys.exit(1)

    with DATA_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    errors = validate_data(data)
    if errors:
        print("\n[GAGAL] Ditemukan error validasi:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print("[OK] Semua pemeriksaan data lolos (no dangling edge, no self-loop, no manual status).")


if __name__ == "__main__":
    main()
