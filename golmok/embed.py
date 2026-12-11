"""Local text embeddings (fastembed / ONNX, CPU). No API key, no network after the first model download."""
from __future__ import annotations

import os
from functools import lru_cache

from .common import EMBED_DIMS, EMBED_MODEL, ROOT


@lru_cache(maxsize=1)
def _model():
    try:
        from fastembed import TextEmbedding
    except ImportError as ex:  # pragma: no cover
        raise SystemExit("This command needs the embedding extra: pip install -r requirements-embed.txt") from ex
    cache = os.environ.get("GOLMOK_MODEL_CACHE", str(ROOT / ".cache" / "fastembed"))
    return TextEmbedding(model_name=EMBED_MODEL, cache_dir=cache)


def embed(texts: list[str]) -> list[list[float]]:
    vecs = [list(map(float, v)) for v in _model().embed(texts, batch_size=32)]
    assert all(len(v) == EMBED_DIMS for v in vecs), "unexpected embedding size"
    return vecs
