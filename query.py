"""
query.py — Hybrid BM25+FAISS retrieval with cross-encoder reranking.

Pipeline:
  1. FAISS dense search (top-20) — semantic similarity
  2. BM25 keyword search (top-20) — exact token match
  3. Reciprocal Rank Fusion — merge and rerank lists
  4. Cross-encoder reranker — final precision pass (top-5)
"""
import pickle
from pathlib import Path

import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from app_paths import app_root

BASE_DIR = app_root()
INDEX_DIR = BASE_DIR / "index_store"
EMBED_MODEL = "BAAI/bge-base-en-v1.5"

_embedder = None
_index    = None
_metadata = None
_bm25     = None

_RRF_K        = 60   # RRF constant — lower = more weight to top results
_COARSE_LIMIT = 20   # candidates fetched from each retriever
_RERANK_LIMIT = 15   # candidates passed to cross-encoder


# ── Loaders ───────────────────────────────────────────────────────────────────

def _load_index():
    global _index, _metadata
    if _index is not None:
        return

    index_path = INDEX_DIR / "chunks.faiss"
    meta_path  = INDEX_DIR / "metadata.pkl"

    if not index_path.exists() or not meta_path.exists():
        raise FileNotFoundError(
            "Index not found. Run first:\n  python ingest.py --pdf_folder ./pdf_folder"
        )

    # CPU FAISS — GPU FAISS has no Windows PyPI wheels; search is <100ms anyway
    _index = faiss.read_index(str(index_path))
    with open(meta_path, "rb") as f:
        _metadata = pickle.load(f)

    # Detect stale index from a different embedding model
    model_tag_path = INDEX_DIR / "embed_model.txt"
    if model_tag_path.exists():
        stored = model_tag_path.read_text(encoding="utf-8").strip()
        if stored != EMBED_MODEL:
            raise RuntimeError(
                f"Index was built with '{stored}' but current model is '{EMBED_MODEL}'. "
                "Delete the index_store/ folder and re-ingest your PDFs."
            )


def _load_bm25():
    global _bm25
    if _bm25 is not None:
        return
    bm25_path = INDEX_DIR / "bm25.pkl"
    if not bm25_path.exists():
        return   # graceful fallback: pure FAISS if BM25 index missing
    with open(bm25_path, "rb") as f:
        _bm25 = pickle.load(f)


def _load_embedder():
    global _embedder
    if _embedder is None:
        torch.set_float32_matmul_precision("high")  # TF32 on Blackwell sm_120
        _embedder = SentenceTransformer(
            EMBED_MODEL,
            device="cuda",
            model_kwargs={"torch_dtype": torch.bfloat16},
        )


# ── Retrieval helpers ─────────────────────────────────────────────────────────

def _faiss_search(query_vec: np.ndarray, limit: int) -> list[tuple[int, float]]:
    """Return [(metadata_idx, score)] from FAISS."""
    try:
        scores, indices = _index.search(query_vec, min(limit, len(_metadata)))
    except (AssertionError, Exception) as exc:
        if not str(exc):
            raise RuntimeError(
                f"Embedding dimension mismatch (index={_index.d}-dim, "
                f"query={query_vec.shape[1]}-dim). "
                "Delete index_store/ and re-ingest your PDFs."
            ) from exc
        raise
    return [(int(idx), float(s)) for idx, s in zip(indices[0], scores[0]) if idx >= 0]


def _bm25_search(tokens: list[str], limit: int) -> list[tuple[int, float]]:
    """Return [(metadata_idx, score)] from BM25."""
    if _bm25 is None:
        return []
    scores = _bm25.get_scores(tokens)
    top_idx = np.argsort(scores)[::-1][:limit]
    return [(int(i), float(scores[i])) for i in top_idx]


def _rrf_fuse(
    faiss_hits: list[tuple[int, float]],
    bm25_hits:  list[tuple[int, float]],
    limit: int,
) -> list[int]:
    """Reciprocal Rank Fusion — returns merged metadata indices sorted by RRF score."""
    rrf: dict[int, float] = {}
    for rank, (idx, _) in enumerate(faiss_hits):
        rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (_RRF_K + rank + 1)
    for rank, (idx, _) in enumerate(bm25_hits):
        rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (_RRF_K + rank + 1)
    return sorted(rrf, key=rrf.__getitem__, reverse=True)[:limit]


# ── Public API ────────────────────────────────────────────────────────────────

def search(query: str, top_k: int = 5) -> list[dict]:
    """
    Hybrid BM25+FAISS + cross-encoder reranked search.
    Returns top_k chunk dicts: {filename, page, text, score}
    """
    _load_index()
    _load_embedder()
    _load_bm25()

    if not _metadata:
        return []

    coarse = min(_COARSE_LIMIT, len(_metadata))

    # ── 1. Dense FAISS retrieval ───────────────────────────────────────────────
    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
        query_vec = _embedder.encode(
            [query],
            prompt_name="query",          # BGE retrieval query prefix
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

    faiss_hits = _faiss_search(query_vec, coarse)

    # ── 2. BM25 keyword retrieval (optional, skip if index missing) ────────────
    bm25_hits = _bm25_search(query.lower().split(), coarse)

    # ── 3. RRF fusion ─────────────────────────────────────────────────────────
    if bm25_hits:
        top_indices = _rrf_fuse(faiss_hits, bm25_hits, limit=_RERANK_LIMIT)
    else:
        # BM25 unavailable — fall back to pure FAISS ordering
        top_indices = [idx for idx, _ in faiss_hits[:_RERANK_LIMIT]]

    # ── 4. Build candidate list (dedup by file+page) ──────────────────────────
    candidates = []
    seen: set[tuple] = set()
    for idx in top_indices:
        if idx >= len(_metadata):
            continue
        chunk = _metadata[idx].copy()
        key = (chunk["filename"], chunk["page"])
        if key not in seen:
            seen.add(key)
            candidates.append(chunk)

    if not candidates:
        return []

    # ── 5. Cross-encoder reranking ────────────────────────────────────────────
    from reranker import rerank
    return rerank(query, candidates, top_k=min(top_k, len(candidates)))
