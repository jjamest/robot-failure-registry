from __future__ import annotations
import numpy as np


def keyword_filter(records: list[dict], query: str) -> list[dict]:
    q = query.lower()
    fields = ["cause", "failure_type", "robot_task", "attempted_solutions", "outcome", "paper_title"]
    return [
        r for r in records
        if any(q in (r.get(f) or "").lower() for f in fields)
    ]


def merge_results(
    semantic_results: list[dict],
    keyword_results: list[dict],
) -> list[dict]:
    seen = {}
    # Semantic results get priority (higher score)
    for r in semantic_results:
        seen[r["id"]] = r
    for r in keyword_results:
        if r["id"] not in seen:
            seen[r["id"]] = r
    return list(seen.values())


def build_faiss_index(records: list[dict], model):
    import faiss
    texts = [
        " ".join(filter(None, [
            r.get("failure_type"), r.get("robot_task"),
            r.get("cause"), r.get("attempted_solutions"),
        ]))
        for r in records
    ]
    if not texts:
        return None, []
    embeddings = model.encode(texts, show_progress_bar=False).astype(np.float32)
    faiss.normalize_L2(embeddings)
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    return index, texts


def semantic_search(
    query: str,
    records: list[dict],
    index,
    model,
    top_k: int = 20,
) -> list[dict]:
    import faiss
    if index is None or not records:
        return []
    q_emb = model.encode([query], show_progress_bar=False).astype(np.float32)
    faiss.normalize_L2(q_emb)
    distances, indices = index.search(q_emb, min(top_k, len(records)))
    results = []
    for dist, idx in zip(distances[0], indices[0]):
        if idx < 0:
            continue
        r = dict(records[idx])
        r["score"] = float(dist)
        results.append(r)
    return results
