import hashlib
import os
import re
import numpy as np
from dotenv import load_dotenv

load_dotenv()

EMBEDDING_DIM = 1536
OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")


def get_openai_api_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


def is_openai_configured() -> bool:
    return bool(get_openai_api_key())


def _fallback_embed_one(text: str) -> list[float]:
    """Deterministic 1536-dim feature hashing embedding (fallback sebelum OPENAI_API_KEY diisi)."""
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens:
        return vec.tolist()

    features = list(tokens)
    for i in range(len(tokens) - 1):
        features.append(f"{tokens[i]}_{tokens[i + 1]}")

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "big")
        idx = val % EMBEDDING_DIM
        sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.tolist()


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str]:
    """
    Menghasilkan embedding untuk daftar teks.
    Returns: (vectors, provider_mode) di mana provider_mode adalah 'openai' atau 'fallback'.
    """
    if not texts:
        return [], ("openai" if is_openai_configured() else "fallback")

    api_key = get_openai_api_key()
    if api_key:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        all_vectors: list[list[float]] = []
        batch_size = 64
        for i in range(0, len(texts), batch_size):
            batch = [t[:8000] if t.strip() else " " for t in texts[i : i + batch_size]]
            resp = client.embeddings.create(model=OPENAI_EMBED_MODEL, input=batch)
            all_vectors.extend([item.embedding for item in resp.data])
        return all_vectors, "openai"

    return [_fallback_embed_one(t) for t in texts], "fallback"


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)
