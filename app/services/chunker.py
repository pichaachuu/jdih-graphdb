import re
import fitz  # PyMuPDF
from app.services.embedder import cosine_similarity, embed_texts

PASAL_HEADER_RE = re.compile(
    r"(?m)^(?:\s*)(Pasal\s+\d+[A-Z]?\b|BAB\s+[IVXLCDM]+\b|Menimbang\s*:|Mengingat\s*:)"
)
PAGE_NUM_RE = re.compile(r"(?m)^\s*-?\s*\d+\s*-?\s*$")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for page in doc:
        raw = page.get_text("text")
        cleaned = PAGE_NUM_RE.sub("", raw)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        if cleaned:
            pages.append(cleaned)
    doc.close()
    return "\n\n".join(pages)


def _split_semantically(
    section_label: str,
    section_text: str,
    max_chars: int = 1400,
    min_chars: int = 350,
    similarity_threshold: float = 0.45,
) -> list[dict]:
    """Pecah satu Pasal/bagian panjang berdasarkan penurunan cosine similarity antar kalimat."""
    sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(section_text) if s.strip()]
    if len(sentences) <= 1:
        # Fallback hard split jika tidak ada tanda titik
        parts = [
            section_text[i : i + max_chars].strip()
            for i in range(0, len(section_text), max_chars)
            if section_text[i : i + max_chars].strip()
        ]
        return [
            {
                "pasal": f"{section_label} (bagian {idx + 1})" if len(parts) > 1 else section_label,
                "text": p,
            }
            for idx, p in enumerate(parts)
        ]

    vectors, _ = embed_texts(sentences)
    chunks: list[str] = []
    current_sents = [sentences[0]]
    current_len = len(sentences[0])

    for i in range(1, len(sentences)):
        sim = cosine_similarity(vectors[i - 1], vectors[i])
        next_len = len(sentences[i])

        should_split = (current_len + next_len > max_chars) or (
            current_len >= min_chars and sim < similarity_threshold
        )

        if should_split:
            chunks.append(" ".join(current_sents).strip())
            current_sents = [sentences[i]]
            current_len = next_len
        else:
            current_sents.append(sentences[i])
            current_len += next_len + 1

    if current_sents:
        chunks.append(" ".join(current_sents).strip())

    return [
        {
            "pasal": f"{section_label} (bagian {idx + 1})" if len(chunks) > 1 else section_label,
            "text": ch,
        }
        for idx, ch in enumerate(chunks)
    ]


def hybrid_pasal_semantic_chunk(
    text: str,
    max_chars: int = 1400,
    similarity_threshold: float = 0.45,
) -> list[dict]:
    """
    Hybrid Pasal + Semantic Chunking:
    1. Deteksi batas struktural peraturan (Menimbang, Mengingat, BAB, Pasal X).
    2. Pasal yang pendek dipertahankan utuh agar konteks hukum tidak terpotong.
    3. Pasal/bagian yang panjang (> max_chars) dipecah secara semantik memakai cosine similarity.
    """
    cleaned_text = text.strip()
    if not cleaned_text:
        return []

    matches = list(PASAL_HEADER_RE.finditer(cleaned_text))
    raw_sections: list[tuple[str, str]] = []

    if not matches:
        raw_sections.append(("Dokumen", cleaned_text))
    else:
        if matches[0].start() > 40:
            preamble = cleaned_text[: matches[0].start()].strip()
            if preamble:
                raw_sections.append(("Pembukaan / Judul", preamble))

        for idx, m in enumerate(matches):
            start = m.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cleaned_text)
            label = re.sub(r"\s+", " ", m.group(1)).rstrip(":").strip()
            body = cleaned_text[start:end].strip()
            if body:
                raw_sections.append((label, body))

    final_chunks: list[dict] = []
    for label, body in raw_sections:
        if len(body) <= max_chars:
            final_chunks.append({"pasal": label, "text": body})
        else:
            final_chunks.extend(
                _split_semantically(
                    section_label=label,
                    section_text=body,
                    max_chars=max_chars,
                    similarity_threshold=similarity_threshold,
                )
            )

    for idx, item in enumerate(final_chunks):
        item["chunk_index"] = idx
    return final_chunks
