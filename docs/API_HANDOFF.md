# Panduan Integrasi API JDIH Knowledge Graph (via Tailscale)

Dokumen ini adalah panduan *handoff* untuk menghubungkan **AI Agent (LangGraph + LangChain + FastAPI)** dengan **JDIH Knowledge Graph API (ArangoDB + FastAPI)** lewat jaringan private **Tailscale**.

---

## 1. Langkah di Laptop Pemilik Graph (Server Data)

### a. Nyalakan ArangoDB & FastAPI
Pastikan Docker (ArangoDB) menyala, lalu jalankan FastAPI dengan `--host 0.0.0.0` agar bisa diakses dari jaringan Tailscale (bukan cuma `localhost`):

```powershell
docker compose up -d
.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### b. Cek IP Tailscale Kamu
Jalankan di PowerShell:
```powershell
tailscale ip -4
```
Catat IP yang muncul (misal: `100.88.12.34`).

### c. Buka Port 8000 di Windows Firewall (jika teman tidak bisa akses)
Jika temanmu kena *timeout* saat akses port `8000`, jalankan sekali di PowerShell (**Run as Administrator**):
```powershell
New-NetFirewallRule -DisplayName "JDIH FastAPI 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
```

### d. Link yang Dikirim ke Teman & Atasan
- **Base URL API (untuk AI Agent teman)**: `http://<IP-TAILSCALE-KAMU>:8000`
- **Dokumentasi Swagger Interaktif (untuk teman tes API)**: `http://<IP-TAILSCALE-KAMU>:8000/docs`
- **Web Visualisasi Graph Vue (untuk atasan)**: `http://<IP-TAILSCALE-KAMU>:8000/ui`

---

## 2. Daftar Endpoint API untuk AI Agent

| Method | Endpoint | Kegunaan untuk AI Agent |
| :--- | :--- | :--- |
| `GET` | `/health` | Cek apakah API & ArangoDB aktif. |
| `GET` | `/peraturan?q={kata_kunci}&jenis={jenis}` | **Langkah 1 AI Agent**: Cari `_key` peraturan (misal `?q=upah` atau `?q=cipta kerja`). |
| `GET` | `/peraturan/{key}/status` | Cek status dinamis (`berlaku`, `diubah`, `dicabut_sebagian`, `dicabut`) + siapa yang mencabut/mengubah. |
| `GET` | `/peraturan/{key}/riwayat` | Lihat kronologi perubahan, pencabutan, dan penetapan suatu peraturan. |
| `GET` | `/peraturan/{key}/dasar-hukum` | Telusur rantai dasar hukum ke atas sampai `uud-1945`. |
| `GET` | `/peraturan/{key}/dampak` | Analisis dampak peraturan turunan jika peraturan `{key}` dicabut. |
| `GET` | `/topik` | Lihat daftar semua `_key` topik yang tersedia (`upah`, `phk`, `tka`, dll.). |
| `GET` | `/topik/{topik}/peraturan` | Cari semua peraturan pada topik tertentu lengkap dengan instansi & statusnya. |
| `GET` | `/analisis/kejanggalan` | Deteksi peraturan aktif yang dasar hukum induknya sudah dicabut seluruhnya. |
| `GET` | `/analisis/berpengaruh?limit=5` | Cari peraturan yang paling banyak dirujuk sebagai dasar hukum. |
| `GET` | `/graph?include_meta=true` | Ambil seluruh `{nodes, edges}` untuk visualisasi web. |
| `GET` | `/chunks/search?q={pertanyaan}&limit=5` | **GraphRAG Search**: Cari isi pasal paling relevan di **Qdrant** + otomatis dilengkapi status hukum dinamis (`berlaku`/`diubah`/`dicabut`) dari ArangoDB. |
| `GET` | `/peraturan/{key}/chunks?pasal={pasal}` | Ambil node **chunk (isi pasal)** milik peraturan tertentu langsung dari ArangoDB (misal `?pasal=Pasal 26`). |
| `POST` | `/ingest/upload` | Upload PDF peraturan → Hybrid Pasal + Semantic Chunking → Qdrant → LLM Extraction (staging verifikasi manusia). |

> **Tips untuk AI Agent:** Selalu panggil `GET /peraturan?q=...` terlebih dahulu jika user bertanya dengan judul bebas (misal *"UU Ketenagakerjaan"*), agar AI mendapatkan `_key` resmi seperti `uu-13-2003` sebelum memanggil endpoint `/status`, `/riwayat`, `/dasar-hukum`, atau `/dampak`.

---

## 3. Contoh LangChain Tools (Siap Copy-Paste untuk Teman)

Temanmu bisa langsung memakai potongan kode Python berikut di proyek **LangChain / LangGraph** mereka (ganti `JDIH_API_BASE` dengan IP Tailscale kamu):

```python
import os
import httpx
from langchain_core.tools import tool

JDIH_API_BASE = os.getenv("JDIH_API_BASE", "http://100.x.y.z:8000")


def _get(path: str, params: dict | None = None):
    with httpx.Client(timeout=15.0) as client:
        res = client.get(f"{JDIH_API_BASE}{path}", params=params)
        res.raise_for_status()
        return res.json()


@tool
def cari_peraturan(q: str = "", jenis: str = "") -> dict:
    """Cari daftar peraturan ketenagakerjaan berdasarkan kata kunci judul/_key dan/atau jenis (UUD, UU, Perppu, PP, Perpres, Permenaker). Gunakan ini dulu untuk mendapatkan _key peraturan."""
    return _get("/peraturan", params={"q": q, "jenis": jenis})


@tool
def cek_status_peraturan(key: str) -> dict:
    """Cek status keberlakuan dinamis suatu peraturan (berlaku/diubah/dicabut) beserta daftar peraturan yang mengubah atau mencabutnya. Parameter key contoh: 'uu-13-2003'."""
    return _get(f"/peraturan/{key}/status")


@tool
def lihat_riwayat_peraturan(key: str) -> dict:
    """Lihat kronologi riwayat perubahan, pencabutan, dan penetapan suatu peraturan berdasarkan _key."""
    return _get(f"/peraturan/{key}/riwayat")


@tool
def telusur_dasar_hukum(key: str) -> dict:
    """Telusur rantai dasar hukum suatu peraturan ke atas hingga UUD 1945."""
    return _get(f"/peraturan/{key}/dasar-hukum")


@tool
def analisis_dampak_pencabutan(key: str) -> dict:
    """Analisis peraturan turunan apa saja yang terdampak jika peraturan dengan _key tertentu dicabut."""
    return _get(f"/peraturan/{key}/dampak")


@tool
def daftar_topik() -> dict:
    """Ambil daftar semua _key topik yang tersedia di JDIH Knowledge Graph."""
    return _get("/topik")


@tool
def cari_peraturan_by_topik(topik: str) -> dict:
    """Ambil daftar peraturan berdasarkan _key topik (misal: 'upah', 'phk', 'tka')."""
    return _get(f"/topik/{topik}/peraturan")


@tool
def deteksi_kejanggalan_hukum() -> dict:
    """Deteksi peraturan yang masih aktif namun dasar hukum induknya sudah dicabut seluruhnya."""
    return _get("/analisis/kejanggalan")


@tool
def peraturan_paling_berpengaruh(limit: int = 5) -> dict:
    """Ambil daftar peraturan yang paling banyak dirujuk sebagai dasar hukum."""
    return _get("/analisis/berpengaruh", params={"limit": limit})


@tool
def cari_isi_pasal(q: str, limit: int = 5, doc_key: str = "") -> dict:
    """Cari potongan isi teks pasal peraturan paling relevan dari Qdrant Vector DB, lengkap dengan status hukum dinamis (berlaku/diubah/dicabut) dari ArangoDB."""
    params = {"q": q, "limit": limit}
    if doc_key:
        params["doc_key"] = doc_key
    return _get("/chunks/search", params=params)


@tool
def ambil_pasal_peraturan(key: str, pasal: str = "") -> dict:
    """Ambil teks pasal (node chunk) milik peraturan tertentu langsung dari ArangoDB berdasarkan _key peraturan dan opsional nomor pasal (misal 'Pasal 26')."""
    params = {"pasal": pasal} if pasal else None
    return _get(f"/peraturan/{key}/chunks", params=params)


JDIH_TOOLS = [
    cari_peraturan,
    cek_status_peraturan,
    lihat_riwayat_peraturan,
    telusur_dasar_hukum,
    analisis_dampak_pencabutan,
    daftar_topik,
    cari_peraturan_by_topik,
    deteksi_kejanggalan_hukum,
    peraturan_paling_berpengaruh,
    cari_isi_pasal,
    ambil_pasal_peraturan,
]
```
