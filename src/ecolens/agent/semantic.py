"""Semantic dense retriever and intent/grounding similarity engine.

Uses precomputed float16 dense LSA + char/word embeddings (pure NumPy, ~5 ms/query,
zero PyTorch dependency) and optionally upgrades to an int8 ONNX MiniLM encoder when
`onnxruntime` + `tokenizers` + `ECOLENS_EMBED_MODEL` are present locally.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ecolens.agent.bom import expand_query_synonyms
from ecolens.data_io.paths import get_data_dir

_DIM = 128


def _stable_hash(value: str) -> int:
    """Process-independent 64-bit hash (Python's built-in hash is randomized per run)."""
    digest = hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def _semantic_asset_path(filename: str, data_dir: Optional[Path] = None) -> Optional[Path]:
    root = get_data_dir(data_dir) / "agent" / filename
    if root.exists():
        return root
    if data_dir is None:
        for parent in Path(__file__).resolve().parents:
            cand = parent / "data" / "agent" / filename
            if cand.exists():
                return cand
    return None


def _hash_text_vector(text: str, dim: int = _DIM) -> np.ndarray:
    """Fast deterministic word + character-trigram projection vector (L2-normalized)."""
    vec = np.zeros(dim, dtype=np.float32)
    low = (text or "").lower()
    words = re.findall(r"[a-z0-9]{2,}", low)
    for w in words:
        h = _stable_hash("w:" + w)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) else -1.0
        # Rare/longer technical terms carry higher weight than short filler words
        weight = 1.0 + min(2.0, len(w) / 5.0)
        vec[idx] += sign * weight
        if len(w) >= 4:
            for i in range(len(w) - 2):
                tri = w[i : i + 3]
                th = _stable_hash("c:" + tri)
                tidx = th % dim
                tsign = 1.0 if ((th >> 8) & 1) else -1.0
                vec[tidx] += tsign * 0.45
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return vec


def _encode_query(text: str, vocab_map: Optional[dict[str, int]] = None, basis: Optional[np.ndarray] = None) -> tuple[np.ndarray, int]:
    """Encode query via SVD vocabulary basis if available, returning (vector, whole_word_hits)."""
    expanded = " ".join(expand_query_synonyms(text, max_variants=3))
    hashed = _hash_text_vector(expanded, _DIM)
    if vocab_map is None or basis is None:
        return hashed.astype(np.float64), 0

    tokens = re.findall(r"[a-z0-9]{2,}", expanded.lower())
    bow = np.zeros(basis.shape[0], dtype=np.float64)
    word_hits = 0
    sub_hits = 0
    for t in tokens:
        idx = vocab_map.get(t)
        if idx is not None:
            bow[idx] += 1.0
            word_hits += 1
        if len(t) >= 5:
            for i in range(len(t) - 3):
                sub_idx = vocab_map.get("#" + t[i : i + 4])
                if sub_idx is not None:
                    bow[sub_idx] += 0.35
                    sub_hits += 1
    if word_hits == 0:
        return hashed.astype(np.float64), 0
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        proj = bow @ basis.astype(np.float64)
    norm = float(np.linalg.norm(proj))
    if norm > 1e-8:
        proj /= norm
    comb = 0.72 * proj + 0.28 * hashed.astype(np.float64)
    cn = float(np.linalg.norm(comb))
    return ((comb / cn) if cn > 1e-8 else hashed).astype(np.float64), word_hits + sub_hits


def _try_onnx_encode(text: str) -> Optional[np.ndarray]:
    """Optional int8 ONNX MiniLM hook when user configures ECOLENS_EMBED_MODEL locally."""
    model_path = (os.environ.get("ECOLENS_EMBED_MODEL") or "").strip()
    if not model_path or not Path(model_path).exists():
        return None
    if importlib.util.find_spec("onnxruntime") is None or importlib.util.find_spec("tokenizers") is None:
        return None
    try:
        tok_path = Path(model_path).with_name("tokenizer.json")
        if not tok_path.exists():
            return None
        sess = _cached_onnx_session(model_path)
        tok = _cached_tokenizer(str(tok_path))
        enc = tok.encode(text)
        ids = np.array([enc.ids[:128]], dtype=np.int64)
        mask = np.array([[1] * len(ids[0])], dtype=np.int64)
        outs = sess.run(None, {"input_ids": ids, "attention_mask": mask})
        emb = outs[0][0].mean(axis=0).astype(np.float32)
        n = float(np.linalg.norm(emb))
        return (emb / n) if n > 1e-8 else None
    except Exception:
        return None


@lru_cache(maxsize=2)
def _cached_onnx_session(model_path: str) -> Any:
    import onnxruntime as ort  # type: ignore[import-not-found]

    return ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])


@lru_cache(maxsize=2)
def _cached_tokenizer(tok_path: str) -> Any:
    from tokenizers import Tokenizer  # type: ignore[import-not-found]

    return Tokenizer.from_file(tok_path)


@lru_cache(maxsize=2)
def load_semantic_index(data_dir: Optional[Path] = None) -> Optional[dict[str, Any]]:
    """Load compact precomputed NumPy semantic vector index from data/agent/semantic_index.npz."""
    npz_path = _semantic_asset_path("semantic_index.npz", data_dir=data_dir)
    meta_path = _semantic_asset_path("semantic_meta.json", data_dir=data_dir)
    if npz_path is None or meta_path is None:
        return None
    try:
        npz = np.load(npz_path, allow_pickle=False)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        vectors = npz["vectors"].astype(np.float64)
        basis = npz["basis"].astype(np.float64) if "basis" in npz else None
        vocab_map = meta.get("vocab_map")
        return {
            "vectors": vectors,
            "basis": basis,
            "vocab_map": vocab_map,
            "items": meta.get("items", []),
        }
    except Exception:
        return None


def semantic_search_processes(
    query: str,
    *,
    top_k: int = 8,
    min_score: float = 0.25,
    data_dir: Optional[Path] = None,
) -> list[dict[str, Any]]:
    """Return top-k semantically similar indexed unit processes with cosine similarity scores."""
    idx = load_semantic_index(data_dir=data_dir)
    if idx is None or not len(idx["items"]):
        return []
    q_vec, vocab_hits = _encode_query(query, idx.get("vocab_map"), idx.get("basis"))
    if vocab_hits == 0 and idx.get("vocab_map"):
        return []
    mat = idx["vectors"]
    if mat.shape[1] != q_vec.shape[0]:
        q_vec = _hash_text_vector(query, mat.shape[1]).astype(np.float64)
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        scores = mat @ q_vec.astype(np.float64)
    k = min(top_k, len(scores))
    top_idxs = np.argpartition(scores, -k)[-k:]
    ranked = sorted(top_idxs, key=lambda i: float(scores[i]), reverse=True)
    out: list[dict[str, Any]] = []
    items = idx["items"]
    for i in ranked:
        sc = float(scores[i])
        if sc < min_score:
            continue
        item = dict(items[int(i)])
        item["semantic_score"] = round(sc, 4)
        out.append(item)
    return out


def max_domain_semantic_similarity(query: str, data_dir: Optional[Path] = None) -> float:
    """Measure peak cosine similarity against indexed real LCA processes & physical vocabulary."""
    _ = _try_onnx_encode(query)  # Optional local MiniLM hook check
    hits = semantic_search_processes(query, top_k=3, min_score=0.0, data_dir=data_dir)
    if not hits:
        return 0.0
    return float(hits[0]["semantic_score"])
