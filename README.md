# JDIH Knowledge Graph — Ketenagakerjaan (ArangoDB)

Graph database peraturan perundang-undangan Indonesia bidang ketenagakerjaan berbasis **ArangoDB** dan **FastAPI** untuk penelusuran status, riwayat perubahan, dasar hukum, serta analisis dampak peraturan.

## Cara Menjalankan dari Nol

### 1. Setup Environment & ArangoDB
```bash
cp .env.example .env
# Edit .env dan isi ARANGO_URL, ARANGO_DB, serta ARANGO_ROOT_PASSWORD
docker compose up -d
```
Buka ArangoDB Web UI di `http://localhost:8529` (login: `root`, password sesuai `.env`).

### 2. Setup Python & Ingest Data
Buat virtual environment dan install dependensi:
```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

Inisialisasi database, named graph (`jdih_graph`), index, validasi data, lalu lakukan *seeding*:
```bash
python scripts/setup_db.py
python scripts/validate.py
python scripts/seed.py
```
> **Idempotency:** Skrip `scripts/seed.py` menggunakan `_key` deterministik dengan `overwrite_mode="replace"`. Menjalankan `python scripts/seed.py` berulang kali tidak akan menimbulkan duplikasi node maupun edge.

### 3. Menjalankan FastAPI & Test
Jalankan server FastAPI (gunakan `--host 0.0.0.0` agar bisa diakses lewat Tailscale):
```powershell
.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- Swagger UI (dokumentasi interaktif): `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

Jalankan unit test API:
```powershell
.venv\Scripts\pytest -v
```

### 4. Menjalankan Frontend Vue 3 (Visualisasi Graph)
```powershell
cd frontend
npm install
npm run dev
```
Buka `http://localhost:5173` di browser.

Untuk *production build* agar langsung bisa dibuka lewat FastAPI di `http://localhost:8000/ui` (cukup 1 server):
```powershell
cd frontend
npm run build
```

> Untuk panduan menghubungkan API ini ke AI Agent (LangGraph/LangChain) lewat Tailscale, lihat [docs/API_HANDOFF.md](docs/API_HANDOFF.md).

---

## Rancangan Graph

![Rancangan Graph JDIH](docs/rancangan-graph.png)

### Konvensi `_key`
Setiap node memakai `_key` deterministik berformat `{jenis}-{nomor}-{tahun}` (huruf kecil, dipisah tanda hubung), contoh: `uu-13-2003`, `perppu-2-2022`, `pp-36-2021`, `uud-1945`. Tujuannya agar proses *import* bersifat idempoten (tidak terjadi duplikasi node/edge jika skrip dijalankan ulang).

### Node (Vertex Collections)
| Collection | Atribut | Keterangan |
| :--- | :--- | :--- |
| `peraturan` | `jenis`, `nomor`, `tahun`, `judul`, `tanggal_berlaku`, `tingkat_hierarki` (1=UUD, 2=UU/Perppu, 3=PP, 4=Perpres, 5=Permen), `url_sumber` | Status peraturan **tidak** disimpan sebagai kolom, melainkan dihitung dinamis via AQL. |
| `instansi` | `nama` | Instansi penerbit peraturan (misal: Pemerintah Pusat, Kementerian Ketenagakerjaan). |
| `topik` | `nama` | Klaster topik ketenagakerjaan (misal: ketenagakerjaan, upah, phk, tka). |

### Edge (Edge Collections)
| Edge | Arah | Atribut | Keterangan |
| :--- | :--- | :--- | :--- |
| `mengubah` | Baru → Lama | `pasal`, `tanggal_berlaku` | Peraturan baru mengubah sebagian ketentuan peraturan lama. |
| `mencabut` | Baru → Lama | `cakupan` (`seluruhnya`/`sebagian`), `tanggal_berlaku` | Peraturan baru mencabut keberlakuan peraturan lama. |
| `menetapkan` | UU → Perppu | `tanggal_berlaku` | UU yang mengesahkan Perppu menjadi UU (contoh: `uu-6-2023` → `perppu-2-2022`). |
| `dasar_hukum` | Bawah → Atas | `pasal_dirujuk` | Peraturan yang merujuk pada peraturan di atasnya (bagian "Mengingat"). |
| `diterbitkan_oleh` | Peraturan → Instansi | - | Instansi penerbit peraturan. |
| `membahas` | Peraturan → Topik | - | Topik utama yang diatur dalam peraturan. |

### Alasan Rancangan Graph
1. **Status tidak disimpan sebagai atribut node `peraturan`**: Status hukum (`berlaku`, `diubah`, `dicabut`) selalu berubah mengikuti peraturan baru. Dengan menghitung status secara dinamis dari edge `mencabut` dan `mengubah` yang masuk (`INBOUND`), data tidak pernah tidak sinkron dan tetap patuh pada prinsip *single source of truth*.
2. **Arah `mengubah`, `mencabut`, dan `menetapkan` dibuat Baru → Lama**: Mengikuti struktur kalimat aktif (*Perppu 2/2022 mencabut UU 11/2020*). Secara teknis di AQL, ini memudahkan pengecekan status lewat traversal `INBOUND` dan membuat data peraturan lama tidak perlu diubah setiap kali ada peraturan baru.
3. **Arah `dasar_hukum` dibuat Bawah → Atas**: Mengikuti hierarki ketergantungan peraturan (PP → UU → UUD 1945). Traversal `OUTBOUND` langsung menelusuri dasar hukum ke atas sampai UUD 1945, sedangkan `INBOUND` langsung dipakai untuk analisis dampak pencabutan ke peraturan turunan di bawahnya.
4. **Atribut pada edge (`pasal`, `cakupan`, `tanggal_berlaku`, `pasal_dirujuk`)**: Disimpan di edge—bukan di node—karena informasi tersebut melekat pada *hubungan* antar dua peraturan, bukan sifat tunggal satu peraturan.

---

## Visualisasi Graph di ArangoDB

Dataset yang di-ingest dari `peraturan.bpk.go.id` mencakup **21 peraturan** (lintas 5 tingkat hierarki: UUD 1945, UU/Perppu, PP, Perpres, dan Permenaker), **3 instansi**, **9 topik**, serta **123 relasi**.

![Visualisasi Graph ArangoDB](docs/jdih_graph.jpg)

---

## Daftar Query AQL
Seluruh query tersimpan di `app/queries.py`:
1. `QUERY_STATUS_PERATURAN` — Hitung status dinamis (`berlaku`, `diubah`, `dicabut_sebagian`, `dicabut`).
2. `QUERY_RIWAYAT_PERATURAN` — Kronologi aksi `mengubah`, `mencabut`, `menetapkan`.
3. `QUERY_DASAR_HUKUM` — Traversal `OUTBOUND` 1..5 hop rantai dasar hukum hingga UUD 1945.
4. `QUERY_ANALISIS_DAMPAK` — Traversal `INBOUND` 1..5 hop peraturan turunan terdampak.
5. `QUERY_DETEKSI_KEJANGGALAN` — Deteksi peraturan aktif yang induknya sudah dicabut seluruhnya.
6. `QUERY_PALING_BERPENGARUH` — Ranking peraturan berdasarkan jumlah rujukan langsung.
7. `QUERY_PERATURAN_BY_TOPIK` — Daftar peraturan per topik lengkap dengan instansi & status dinamis.
8. `QUERY_LIST_PERATURAN` — Pencarian peraturan berdasarkan kata kunci judul/`_key` dan jenis.
9. `QUERY_GRAPH_DATA` — Ekstraksi `{nodes, edges}` lengkap untuk visualisasi graph di Vue.
10. `QUERY_LIST_TOPIK` — Daftar semua topik beserta jumlah peraturannya.

## Endpoint FastAPI
| Method | Endpoint | Keterangan |
| :--- | :--- | :--- |
| `GET` | `/health` | Cek koneksi ArangoDB & total peraturan |
| `GET` | `/peraturan` | List & cari peraturan (`?q=...&jenis=...`) |
| `GET` | `/peraturan/{key}/status` | Status dinamis peraturan |
| `GET` | `/peraturan/{key}/riwayat` | Riwayat perubahan/pencabutan/penetapan |
| `GET` | `/peraturan/{key}/dasar-hukum` | Rantai dasar hukum ke atas |
| `GET` | `/peraturan/{key}/dampak` | Analisis dampak pencabutan ke bawah |
| `GET` | `/topik` | Daftar semua topik |
| `GET` | `/topik/{topik}/peraturan` | Peraturan berdasarkan topik |
| `GET` | `/analisis/kejanggalan` | Deteksi kejanggalan dasar hukum |
| `GET` | `/analisis/berpengaruh` | Peraturan paling berpengaruh (`?limit=5`) |
| `GET` | `/graph` | Data `{nodes, edges}` (`?include_meta=true`) |
| `GET` | `/ui` | Web Visualisasi Graph Vue (setelah `npm run build`) |
