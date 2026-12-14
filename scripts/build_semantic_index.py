"""Build compact semantic NumPy SVD + hashing vector index for all indexed DB processes."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

from ecolens.agent.semantic import _DIM, _encode_query
from ecolens.data_io.paths import get_data_dir
from ecolens.databases import DatabaseStore


def build_semantic_index(output_dir: Path, max_vocab: int = 2000) -> tuple[int, int]:
    store = DatabaseStore()
    all_procs = []
    seen_keys: set[tuple[str, str]] = set()
    offset = 0
    while True:
        batch = store.search_processes(q="", limit=200, offset=offset)
        if not batch:
            break
        for p in batch:
            k = (p.db_id, p.process_id)
            if k not in seen_keys:
                seen_keys.add(k)
                all_procs.append(p)
        if len(batch) < 200:
            break
        offset += 200

    # Build filtered corpus vocabulary (words + 4-char subwords) across indexed DB names & categories
    df: Counter[str] = Counter()
    docs: list[list[str]] = []
    items: list[dict[str, str]] = []

    for p in all_procs:
        text = f"{p.name} {p.category} {p.sub_category}".lower()
        toks = re.findall(r"[a-z0-9]{2,}", text)
        feats: list[str] = list(toks)
        for t in toks:
            if len(t) >= 5:
                for i in range(len(t) - 3):
                    feats.append("#" + t[i : i + 4])
        uniq = set(feats)
        for f in uniq:
            df[f] += 1
        docs.append(feats)
        items.append(
            {
                "db_id": p.db_id,
                "process_id": p.process_id,
                "name": p.name,
                "geography": p.geography or "",
                "unit": p.unit or "",
                "category": p.category or "",
            }
        )

    vocab = [w for w, cnt in df.most_common(max_vocab) if cnt >= 2]
    vocab_map = {w: i for i, w in enumerate(vocab)}
    n_docs = len(docs)
    n_vocab = len(vocab)

    if n_docs == 0 or n_vocab == 0:
        raise RuntimeError("No indexed database processes found to build semantic index.")

    # Compute IDF-weighted sparse/dense matrix -> randomized SVD to _DIM components using float64
    idf = np.array([np.log((n_docs + 1.0) / (df[w] + 1.0)) + 1.0 for w in vocab], dtype=np.float64)
    X = np.zeros((n_docs, n_vocab), dtype=np.float64)
    for row_idx, feats in enumerate(docs):
        for f in feats:
            cidx = vocab_map.get(f)
            if cidx is not None:
                X[row_idx, cidx] += idf[cidx]

    rng = np.random.default_rng(42)
    omega = rng.standard_normal((n_vocab, _DIM + 16), dtype=np.float64)
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        Y = X @ omega
        Q, _ = np.linalg.qr(Y)
        B = Q.T @ X
    _u_b, _s, vt = np.linalg.svd(B, full_matrices=False)
    basis = vt[:_DIM, :].T.astype(np.float64)

    vectors = np.zeros((n_docs, _DIM), dtype=np.float16)
    for i, item in enumerate(items):
        q_txt = f"{item['name']} {item['category']}"
        vec, _hits = _encode_query(q_txt, vocab_map=vocab_map, basis=basis)
        vectors[i] = vec.astype(np.float16)

    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_dir / "semantic_index.npz",
        vectors=vectors,
        basis=basis.astype(np.float16),
    )
    (output_dir / "semantic_meta.json").write_text(
        json.dumps({"version": 1, "dim": _DIM, "vocab_map": vocab_map, "items": items}, separators=(",", ":")),
        encoding="utf-8",
    )
    return n_docs, n_vocab


if __name__ == "__main__":
    out_dir = get_data_dir() / "agent"
    nd, nv = build_semantic_index(out_dir)
    print(f"Built semantic index: {nd} processes x {_DIM} dims (vocab={nv})")
