"""Optional local semantic layer (Sentence Transformers). Fully offline: the model must already be
present in a local folder; nothing is downloaded at runtime. Embeddings of the reference titles are
cached on disk."""
from __future__ import annotations
import hashlib
import os
from functools import lru_cache
from pathlib import Path
import numpy as np
import config


def semantic_status(model_dir=None) -> tuple[bool, str]:
    d = Path(model_dir or config.SEMANTIC_MODEL_DIR)
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        return False, "sentence-transformers is not installed (pip install sentence-transformers)."
    if not d.exists() or not any(d.iterdir()):
        return False, f"No local model found in {d}."
    return True, f"Local model: {d.name}"


@lru_cache(maxsize=1)
def load_encoder(model_dir: str):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_dir, device="cpu")


class SemanticEngine:
    """Cosine similarity between queries and reference texts. `encoder` needs
    .encode(list_of_str, batch_size=, normalize_embeddings=, show_progress_bar=) -> array
    (a SentenceTransformer, or any compatible object, e.g. a test double)."""

    def __init__(self, encoder, texts: list[str], cache_dir=None, model_name: str = ""):
        self.encoder, self.texts = encoder, list(texts)
        key = hashlib.sha256(("\n".join(self.texts) + "|" + model_name).encode("utf-8")).hexdigest()[:16]
        path = Path(cache_dir) / f"emb_{key}.npy" if cache_dir else None
        emb = np.load(path) if path is not None and path.exists() else None
        if emb is None:
            emb = self._encode(self.texts)
            if path is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                np.save(path, emb)
        self.emb = emb

    def _encode(self, texts) -> np.ndarray:
        return np.asarray(self.encoder.encode(list(texts), batch_size=64, normalize_embeddings=True,
                                              show_progress_bar=False), dtype=np.float32)

    def scores(self, queries: list[str]) -> np.ndarray:
        return np.clip(self._encode(queries) @ self.emb.T, 0.0, 1.0)
