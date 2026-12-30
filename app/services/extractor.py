import json
import os
import re
from pydantic import BaseModel, Field

from app.services.embedder import get_openai_api_key

OPENAI_LLM_MODEL = os.getenv("OPENAI_LLM_MODEL", "gpt-4o-mini")

HIERARCHY_MAP = {
    "UUD": 1,
    "UU": 2,
    "Perppu": 2,
    "PP": 3,
    "Perpres": 4,
    "Permenaker": 5,
    "Permen": 5,
}

TOPIK_KEYWORDS = {
    "ketenagakerjaan": ("Ketenagakerjaan", ["ketenagakerjaan", "pekerja", "buruh"]),
    "cipta-kerja": ("Cipta Kerja", ["cipta kerja"]),
    "upah": ("Upah", ["upah", "pengupahan", "thr", "tunjangan hari raya"]),
    "phk": ("Pemutusan Hubungan Kerja", ["pemutusan hubungan kerja", "phk", "pesangon"]),
    "tka": ("Tenaga Kerja Asing", ["tenaga kerja asing", "tka"]),
    "jkp": ("Jaminan Kehilangan Pekerjaan", ["jaminan kehilangan pekerjaan", "jkp"]),
    "jaminan-sosial": ("Jaminan Sosial", ["jaminan sosial", "bpjs", "sjsn"]),
    "hubungan-industrial": ("Hubungan Industrial", ["hubungan industrial", "serikat pekerja", "pkwt"]),
}


class CandidatePeraturan(BaseModel):
    key: str = Field(..., description="Format {jenis}-{nomor}-{tahun}, huruf kecil")
    jenis: str = "UU"
    nomor: str = ""
    tahun: int = 2024
    judul: str = ""
    tanggal_berlaku: str = ""
    tingkat_hierarki: int = 2
    url_sumber: str = ""


class CandidateRelation(BaseModel):
    edge_type: str = Field(
        ...,
        description="Salah satu: mengubah, mencabut, menetapkan, dasar_hukum, diterbitkan_oleh, membahas",
    )
    from_id: str = Field(..., description="Format collection/key, misal peraturan/pp-51-2023")
    to_id: str = Field(..., description="Format collection/key, misal peraturan/pp-36-2021")
    detail: str = ""
    tanggal_berlaku: str = ""
    evidence: str = ""
    approved: bool = True


class ExtractionResult(BaseModel):
    mode: str = "fallback"
    peraturan: CandidatePeraturan
    instansi_key: str = "pemerintah-pusat"
    instansi_nama: str = "Pemerintah Pusat"
    topik_keys: list[str] = Field(default_factory=list)
    relations: list[CandidateRelation] = Field(default_factory=list)


def _slug_jenis(raw: str) -> tuple[str, str]:
    low = raw.lower()
    if "peraturan pemerintah pengganti" in low or "perppu" in low or "perpu" in low:
        return "Perppu", "perppu"
    if "peraturan pemerintah" in low or low == "pp":
        return "PP", "pp"
    if "peraturan presiden" in low or "perpres" in low:
        return "Perpres", "perpres"
    if "peraturan menteri ketenagakerjaan" in low or "permenaker" in low:
        return "Permenaker", "permenaker"
    if "peraturan menteri" in low or "permen" in low:
        return "Permen", "permen"
    if "undang-undang dasar" in low or "uud" in low:
        return "UUD", "uud"
    return "UU", "uu"


def _infer_main_peraturan(full_text: str, filename: str, url_sumber: str) -> CandidatePeraturan:
    head = full_text[:3000]
    pattern = re.compile(
        r"(UNDANG-UNDANG|PERATURAN\s+PEMERINTAH\s+PENGGANTI\s+UNDANG-UNDANG|PERATURAN\s+PEMERINTAH|PERATURAN\s+PRESIDEN|PERATURAN\s+MENTERI\s+KETENAGAKERJAAN|PERATURAN\s+MENTERI)\s+(?:REPUBLIK\s+INDONESIA\s+)?(?:NOMOR|NO\.?)\s+(\d+[A-Z]?)\s+TAHUN\s+(\d{4})(?:\s+TENTANG\s+([^\n]+(?:\n[^\n]{3,90})?))?",
        re.IGNORECASE,
    )
    m = pattern.search(head)
    if m:
        raw_jenis = re.sub(r"\s+", " ", m.group(1)).strip()
        jenis, slug = _slug_jenis(raw_jenis)
        nomor = m.group(2).strip()
        tahun = int(m.group(3))
        tentang = re.sub(r"\s+", " ", m.group(4)).strip().title() if m.group(4) else ""
        judul = (
            f"{raw_jenis.title()} Nomor {nomor} Tahun {tahun} tentang {tentang}"
            if tentang
            else f"{raw_jenis.title()} Nomor {nomor} Tahun {tahun}"
        )
        return CandidatePeraturan(
            key=f"{slug}-{nomor.lower()}-{tahun}",
            jenis=jenis,
            nomor=nomor,
            tahun=tahun,
            judul=judul,
            tingkat_hierarki=HIERARCHY_MAP.get(jenis, 2),
            url_sumber=url_sumber,
        )

    # Fallback dari nama file (mendukung: uu-6-2026, uu-nomor-6-2026, UU_No_6_Tahun_2026, dll.)
    stem = os.path.splitext(os.path.basename(filename))[0].lower()
    stem = re.sub(r"[^a-z0-9]+", "-", stem).strip("-") or "peraturan-baru-2025"
    fm = re.search(
        r"\b(uud|perppu|perpu|permenaker|perpres|permen|uu|pp)-(?:(?:nomor|no)-)?(\d+[a-z]?)-(?:tahun-)?(\d{4})\b",
        stem,
    )
    if fm:
        jenis, slug = _slug_jenis(fm.group(1))
        nomor = fm.group(2)
        tahun = int(fm.group(3))
        return CandidatePeraturan(
            key=f"{slug}-{nomor}-{tahun}",
            jenis=jenis,
            nomor=nomor,
            tahun=tahun,
            judul=f"{jenis} Nomor {nomor} Tahun {tahun}",
            tingkat_hierarki=HIERARCHY_MAP.get(jenis, 2),
            url_sumber=url_sumber,
        )

    return CandidatePeraturan(
        key=stem,
        jenis="UU",
        nomor="-",
        tahun=2025,
        judul=stem.replace("-", " ").title(),
        tingkat_hierarki=2,
        url_sumber=url_sumber,
    )


def _find_reg_refs(text: str) -> list[tuple[str, str]]:
    """Cari referensi peraturan di dalam potongan teks -> list[(reg_key, matched_text)]."""
    refs: list[tuple[str, str]] = []
    if re.search(r"Undang-Undang\s+Dasar\s+.*1945|UUD\s+1945", text, re.IGNORECASE):
        refs.append(("uud-1945", "Undang-Undang Dasar Negara Republik Indonesia Tahun 1945"))

    ref_re = re.compile(
        r"(Undang-Undang|Peraturan Pemerintah Pengganti Undang-Undang|Peraturan Pemerintah|Peraturan Presiden|Peraturan Menteri Ketenagakerjaan|Peraturan Menteri)\s+Nomor\s+(\d+)\s+Tahun\s+(\d{4})",
        re.IGNORECASE,
    )
    for m in ref_re.finditer(text):
        _, slug = _slug_jenis(m.group(1))
        key = f"{slug}-{m.group(2)}-{m.group(3)}"
        refs.append((key, m.group(0)))

    seen = set()
    unique = []
    for k, label in refs:
        if k not in seen:
            seen.add(k)
            unique.append((k, label))
    return unique


def _fallback_extract(
    full_text: str,
    chunks: list[dict],
    filename: str,
    url_sumber: str,
) -> ExtractionResult:
    peraturan = _infer_main_peraturan(full_text, filename, url_sumber)
    src_id = f"peraturan/{peraturan.key}"

    if peraturan.jenis in ("Permenaker", "Permen"):
        instansi_key, instansi_nama = "kemnaker", "Kementerian Ketenagakerjaan"
    elif peraturan.jenis == "UUD":
        instansi_key, instansi_nama = "mpr", "Majelis Permusyawaratan Rakyat"
    else:
        instansi_key, instansi_nama = "pemerintah-pusat", "Pemerintah Pusat"

    lower_text = full_text.lower()
    topik_keys = []
    for tkey, (_, keywords) in TOPIK_KEYWORDS.items():
        if any(kw in lower_text for kw in keywords):
            topik_keys.append(tkey)
    if not topik_keys:
        topik_keys = ["ketenagakerjaan"]

    relations: list[CandidateRelation] = [
        CandidateRelation(
            edge_type="diterbitkan_oleh",
            from_id=src_id,
            to_id=f"instansi/{instansi_key}",
            evidence=f"Penerbit terdeteksi dari jenis peraturan ({peraturan.jenis}).",
        )
    ]
    for tkey in topik_keys:
        relations.append(
            CandidateRelation(
                edge_type="membahas",
                from_id=src_id,
                to_id=f"topik/{tkey}",
                evidence=f"Kata kunci topik '{tkey}' ditemukan di teks peraturan.",
            )
        )

    seen_rel = set()

    # 1. Cek bagian Mengingat -> dasar_hukum
    mengingat_chunks = [c for c in chunks if "mengingat" in c["pasal"].lower()]
    mengingat_text = "\n".join(c["text"] for c in mengingat_chunks) or full_text[:5000]
    for target_key, snippet in _find_reg_refs(mengingat_text):
        if target_key == peraturan.key:
            continue
        sig = ("dasar_hukum", src_id, f"peraturan/{target_key}")
        if sig not in seen_rel:
            seen_rel.add(sig)
            relations.append(
                CandidateRelation(
                    edge_type="dasar_hukum",
                    from_id=src_id,
                    to_id=f"peraturan/{target_key}",
                    detail="Dirujuk pada bagian Mengingat",
                    evidence=snippet,
                )
            )

    # 2. Cek indikasi mencabut / mengubah di seluruh chunk
    for ch in chunks:
        txt = ch["text"]
        low = txt.lower()
        if "dicabut dan dinyatakan tidak berlaku" in low or "mencabut" in low:
            for target_key, snippet in _find_reg_refs(txt):
                if target_key == peraturan.key:
                    continue
                sig = ("mencabut", src_id, f"peraturan/{target_key}")
                if sig not in seen_rel:
                    seen_rel.add(sig)
                    relations.append(
                        CandidateRelation(
                            edge_type="mencabut",
                            from_id=src_id,
                            to_id=f"peraturan/{target_key}",
                            detail="seluruhnya",
                            tanggal_berlaku=peraturan.tanggal_berlaku,
                            evidence=f"[{ch['pasal']}] {txt[:220]}...",
                        )
                    )
        if "perubahan atas" in low or "ketentuan dalam" in low and "diubah" in low:
            for target_key, snippet in _find_reg_refs(txt):
                if target_key == peraturan.key:
                    continue
                sig = ("mengubah", src_id, f"peraturan/{target_key}")
                if sig not in seen_rel:
                    seen_rel.add(sig)
                    relations.append(
                        CandidateRelation(
                            edge_type="mengubah",
                            from_id=src_id,
                            to_id=f"peraturan/{target_key}",
                            detail=ch["pasal"],
                            tanggal_berlaku=peraturan.tanggal_berlaku,
                            evidence=f"[{ch['pasal']}] {txt[:220]}...",
                        )
                    )

    return ExtractionResult(
        mode="fallback",
        peraturan=peraturan,
        instansi_key=instansi_key,
        instansi_nama=instansi_nama,
        topik_keys=topik_keys,
        relations=relations,
    )


def extract_graph_candidates(
    full_text: str,
    chunks: list[dict],
    filename: str,
    existing_keys: dict[str, list[str]],
    url_sumber: str = "",
) -> ExtractionResult:
    """
    Ekstrak kandidat entitas (vertex) & relasi (edge) dari dokumen peraturan.
    - Jika OPENAI_API_KEY ada di .env -> pakai OpenAI gpt-4o-mini Structured JSON Output.
    - Jika belum ada -> pakai fallback regex hukum Indonesia agar pipeline tetap bisa dites.
    """
    api_key = get_openai_api_key()
    if not api_key:
        return _fallback_extract(full_text, chunks, filename, url_sumber)

    from openai import OpenAI

    client = OpenAI(api_key=api_key)

    # Ambil bagian awal (judul, menimbang, mengingat) + akhir (ketentuan penutup/pencabutan) + sampel pasal
    selected_text = full_text[:10000]
    if len(full_text) > 14000:
        selected_text += "\n\n[...]\n\n" + full_text[-4000:]

    system_prompt = (
        "Anda adalah analis hukum Indonesia untuk sistem JDIH Knowledge Graph (ArangoDB). "
        "Ekstrak entitas peraturan utama, instansi penerbit, topik, dan semua relasi hukum yang eksplisit "
        "(mengubah, mencabut, menetapkan, dasar_hukum, diterbitkan_oleh, membahas) dalam format JSON valid.\n"
        "Aturan ketat:\n"
        "1. Format _key peraturan selalu huruf kecil: {jenis}-{nomor}-{tahun}, contoh: uu-13-2003, pp-51-2023, perppu-2-2022, uud-1945.\n"
        "2. tingkat_hierarki: 1=UUD, 2=UU/Perppu, 3=PP, 4=Perpres, 5=Permenaker/Permen.\n"
        "3. Arah mengubah/mencabut/menetapkan = Baru -> Lama; arah dasar_hukum = Bawah -> Atas.\n"
        "4. Sertakan kutipan singkat 'evidence' dari teks sumber untuk setiap relasi agar manusia dapat memverifikasi.\n"
        "5. Gunakan _key yang sudah ada jika merujuk peraturan/instansi/topik yang sama:\n"
        f"   - Peraturan ada: {existing_keys.get('peraturan', [])}\n"
        f"   - Instansi ada: {existing_keys.get('instansi', [])}\n"
        f"   - Topik ada: {existing_keys.get('topik', [])}\n"
        "Kembalikan JSON persis sesuai skema: "
        '{"peraturan": {"key": "...", "jenis": "...", "nomor": "...", "tahun": 2024, "judul": "...", "tanggal_berlaku": "YYYY-MM-DD", "tingkat_hierarki": 3, "url_sumber": "..."}, '
        '"instansi_key": "...", "instansi_nama": "...", "topik_keys": ["..."], '
        '"relations": [{"edge_type": "...", "from_id": "peraturan/...", "to_id": "peraturan/...", "detail": "...", "tanggal_berlaku": "", "evidence": "...", "approved": true}]}'
    )

    resp = client.chat.completions.create(
        model=OPENAI_LLM_MODEL,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Nama file: {filename}\nURL sumber: {url_sumber}\n\nTeks dokumen:\n{selected_text}",
            },
        ],
    )

    raw_json = resp.choices[0].message.content or "{}"
    parsed = json.loads(raw_json)
    if url_sumber and isinstance(parsed.get("peraturan"), dict) and not parsed["peraturan"].get("url_sumber"):
        parsed["peraturan"]["url_sumber"] = url_sumber
    parsed["mode"] = "openai"
    return ExtractionResult.model_validate(parsed)
