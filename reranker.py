"""
reranker.py — Cross-encoder reranker for RAG retrieval.

Retrieves coarse top-K from FAISS/BM25, then reranks with a cross-encoder
that reads query + document jointly for much higher precision.
"""
from sentence_transformers.cross_encoder import CrossEncoder

RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

_reranker = None


def _load_reranker():
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(
            RERANKER_MODEL,
            device="cuda",
            max_length=512,
        )


def rerank(query: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
    """
    Rerank candidates using cross-encoder. Returns top_k chunks with 'score'
    set to the cross-encoder relevance score.
    """
    if not chunks:
        return []

    _load_reranker()

    pairs = [(query, c["text"]) for c in chunks]
    scores = _reranker.predict(pairs, show_progress_bar=False)

    ranked = sorted(zip(scores, chunks), key=lambda x: x[0], reverse=True)

    results = []
    for score, chunk in ranked[:top_k]:
        c = chunk.copy()
        c["score"] = float(score)   # overwrite retrieval score with rerank score
        results.append(c)

    return results
