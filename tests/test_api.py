from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["total_peraturan"] >= 20


def test_status_dicabut_dan_diubah():
    res_cabut = client.get("/peraturan/uu-11-2020/status")
    assert res_cabut.status_code == 200
    assert res_cabut.json()["status"] == "dicabut"

    res_ubah = client.get("/peraturan/uu-13-2003/status")
    assert res_ubah.status_code == 200
    assert res_ubah.json()["status"] == "diubah"


def test_status_not_found():
    res = client.get("/peraturan/uu-999-9999/status")
    assert res.status_code == 404


def test_riwayat_peraturan():
    res = client.get("/peraturan/uu-13-2003/riwayat")
    assert res.status_code == 200
    riwayat = res.json()["riwayat"]
    assert len(riwayat) >= 2
    assert any(r["oleh_key"] == "perppu-2-2022" for r in riwayat)


def test_dasar_hukum_multihop():
    res = client.get("/peraturan/permenaker-8-2021/dasar-hukum")
    assert res.status_code == 200
    keys = [d["_key"] for d in res.json()["dasar_hukum"]]
    assert "pp-34-2021" in keys
    assert "uud-1945" in keys


def test_analisis_dampak_multihop():
    res = client.get("/peraturan/uu-13-2003/dampak")
    assert res.status_code == 200
    body = res.json()
    assert body["total_terdampak"] >= 10
    assert any(d["jarak_dampak"] == 2 for d in body["terdampak"])


def test_deteksi_kejanggalan():
    res = client.get("/analisis/kejanggalan")
    assert res.status_code == 200
    body = res.json()
    assert body["total_kejanggalan"] == 6


def test_paling_berpengaruh():
    res = client.get("/analisis/berpengaruh?limit=5")
    assert res.status_code == 200
    peraturan = res.json()["peraturan"]
    assert len(peraturan) == 5
    assert peraturan[0]["_key"] == "uud-1945"


def test_peraturan_by_topik_dan_404():
    res = client.get("/topik/upah/peraturan")
    assert res.status_code == 200
    assert res.json()["total"] == 8

    res_404 = client.get("/topik/topik-tidak-ada/peraturan")
    assert res_404.status_code == 404

def test_list_dan_search_peraturan():
    res = client.get("/peraturan?q=upah")
    assert res.status_code == 200
    assert res.json()["total"] >= 3


def test_graph_endpoint():
    res_full = client.get("/graph?include_meta=true")
    assert res_full.status_code == 200
    assert res_full.json()["total_nodes"] == 33  # 21 peraturan + 3 instansi + 9 topik
    assert res_full.json()["total_edges"] == 123

    res_only_reg = client.get("/graph?include_meta=false")
    assert res_only_reg.status_code == 200
    assert res_only_reg.json()["total_nodes"] == 21


def test_list_topik():
    res = client.get("/topik")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 9
    keys = [t["_key"] for t in body["topik"]]
    assert "upah" in keys


def test_ui_endpoint():
    res = client.get("/ui/")
    assert res.status_code == 200
    assert "JDIH Knowledge Graph" in res.text


