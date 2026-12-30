from fastapi.testclient import TestClient
from app.main import app
from app.services.chunker import hybrid_pasal_semantic_chunk
from app.services.extractor import extract_graph_candidates

client = TestClient(app)


SAMPLE_REGULATION_TEXT = """
PERATURAN PEMERINTAH REPUBLIK INDONESIA
NOMOR 51 TAHUN 2023
TENTANG PERUBAHAN ATAS PERATURAN PEMERINTAH NOMOR 36 TAHUN 2021 TENTANG PENGUPAHAN

Menimbang:
bahwa untuk menjaga daya beli pekerja/buruh perlu dilakukan penyesuaian ketentuan pengupahan.

Mengingat:
1. Pasal 5 ayat (2) Undang-Undang Dasar Negara Republik Indonesia Tahun 1945;
2. Undang-Undang Nomor 13 Tahun 2003 tentang Ketenagakerjaan;
3. Undang-Undang Nomor 6 Tahun 2023 tentang Penetapan Peraturan Pemerintah Pengganti Undang-Undang Nomor 2 Tahun 2022 tentang Cipta Kerja Menjadi Undang-Undang;

Pasal 1
Beberapa ketentuan dalam Peraturan Pemerintah Nomor 36 Tahun 2021 tentang Pengupahan diubah sebagai berikut.

Pasal 26
Penyesuaian nilai Upah Minimum dihitung dengan mempertimbangkan pertumbuhan ekonomi, inflasi, dan indeks tertentu.
"""


def test_hybrid_pasal_semantic_chunker():
    chunks = hybrid_pasal_semantic_chunk(SAMPLE_REGULATION_TEXT, max_chars=800)
    assert len(chunks) >= 4
    labels = [c["pasal"] for c in chunks]
    assert any("Mengingat" in lbl for lbl in labels)
    assert any("Pasal 1" in lbl for lbl in labels)
    assert any("Pasal 26" in lbl for lbl in labels)


def test_fallback_extractor_detects_entities_and_relations(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    chunks = hybrid_pasal_semantic_chunk(SAMPLE_REGULATION_TEXT)
    result = extract_graph_candidates(
        full_text=SAMPLE_REGULATION_TEXT,
        chunks=chunks,
        filename="pp-51-2023.pdf",
        existing_keys={"peraturan": ["uud-1945", "uu-13-2003", "pp-36-2021"], "instansi": [], "topik": []},
    )
    assert result.mode == "fallback"
    assert result.peraturan.key == "pp-51-2023"
    assert result.peraturan.jenis == "PP"
    rel_targets = {(r.edge_type, r.to_id) for r in result.relations}
    assert ("dasar_hukum", "peraturan/uud-1945") in rel_targets
    assert ("dasar_hukum", "peraturan/uu-13-2003") in rel_targets
    assert ("mengubah", "peraturan/pp-36-2021") in rel_targets


def test_ingest_status_endpoint():
    res = client.get("/ingest/status")
    assert res.status_code == 200
    body = res.json()
    assert "openai_configured" in body
    assert "qdrant" in body
    assert body["mode"] in ("openai", "fallback")


def test_list_drafts_endpoint():
    res = client.get("/ingest/drafts")
    assert res.status_code == 200
    assert "drafts" in res.json()


def test_filename_key_normalization(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for fname, expected in [
        ("UU Nomor 6 Tahun 2026.pdf", "uu-6-2026"),
        ("uu-nomor-6-2026.pdf", "uu-6-2026"),
        ("PP_No_36_Tahun_2021.pdf", "pp-36-2021"),
        ("Perpu Nomor 2 Tahun 2022.pdf", "perppu-2-2022"),
    ]:
        res = extract_graph_candidates(
            full_text="Pasal 1 Ketentuan umum ketenagakerjaan.",
            chunks=[{"chunk_index": 0, "pasal": "Pasal 1", "text": "Ketentuan umum."}],
            filename=fname,
            existing_keys={"peraturan": [], "instansi": [], "topik": []},
        )
        assert res.peraturan.key == expected


def test_peraturan_chunks_and_graph_include_chunks():
    res = client.get("/peraturan/uu-13-2003/chunks")
    assert res.status_code == 200
    body = res.json()
    assert body["peraturan"] == "uu-13-2003"
    assert isinstance(body["chunks"], list)

    res_graph = client.get("/graph?include_meta=true&include_chunks=true")
    assert res_graph.status_code == 200
    assert "nodes" in res_graph.json()


