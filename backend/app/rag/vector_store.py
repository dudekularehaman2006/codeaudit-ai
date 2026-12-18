import hashlib  # Deterministic hashing for offline fallback embeddings
import json  # Serializes chunk metadata beside FAISS binary index
import re  # Splits identifiers into tokens for fallback vectorization
from pathlib import Path  # Cross-platform cache directory paths

import faiss  # Facebook AI Similarity Search vector index library
import numpy as np  # Dense float32 matrix operations for normalized embeddings

from app.auditor.engine import parse_single_source  # Re-parses DB source snapshots on cache miss
from app.config import settings  # Provides CACHE_DIR setting
from app.parser.base import ParsedFile  # Parsed file container
from app.rag.chunker import CodeChunk, chunk_parsed_files  # AST-boundary chunker

_FALLBACK_DIM = 384  # Matches BAAI/bge-small-en-v1.5 384-dimensional vector space
_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # Identifier tokenizer


class EmbeddingBackend:
    """Lazy-loading embedding provider using fastembed with deterministic offline fallback."""

    def __init__(self) -> None:
        self._model = None  # Cached TextEmbedding instance
        self._failed = False  # Prevents retrying model download if offline

    def _get_model(self):
        """Lazily load fastembed ONNX model on first embed call."""
        if self._model is not None or self._failed:
            return self._model
        try:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
        except Exception:
            self._failed = True
            self._model = None
        return self._model

    @staticmethod
    def _hash_embed(texts: list[str]) -> np.ndarray:
        """Compute L2-normalized feature-hashed vectors when fastembed is unavailable offline."""
        matrix = np.zeros((len(texts), _FALLBACK_DIM), dtype="float32")
        for row_idx, text in enumerate(texts):
            tokens = _TOKEN_RE.findall(text.lower()) or [text.lower() or "empty"]
            for tok in tokens:
                parts = [p for p in tok.split("_") if p] or [tok]  # Include snake_case subtokens
                for part in [tok, *parts]:
                    digest = hashlib.blake2b(part.encode("utf-8"), digest_size=8).digest()
                    bucket = int.from_bytes(digest[:4], "little") % _FALLBACK_DIM
                    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                    matrix[row_idx, bucket] += sign
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0  # Guard against division by zero on empty strings
        return matrix / norms

    def embed(self, texts: list[str]) -> np.ndarray:
        """Generate unit-normalized float32 embeddings for a batch of code/query strings."""
        if not texts:
            return np.zeros((0, _FALLBACK_DIM), dtype="float32")

        model = self._get_model()
        if model is not None:
            try:
                vecs = np.array(list(model.embed(texts)), dtype="float32")
                norms = np.linalg.norm(vecs, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                return vecs / norms  # Normalize so inner product equals cosine similarity
            except Exception:
                self._failed = True

        return self._hash_embed(texts)


_embedder = EmbeddingBackend()  # Process-wide singleton embedding backend


def _scan_cache_dir(scan_id: str) -> Path:
    """Return filesystem cache folder path for a given scan UUID."""
    return Path(settings.cache_dir) / scan_id


def build_scan_index(scan_id: str, chunks: list[CodeChunk]) -> int:
    """Embed AST code chunks and persist a FAISS cosine-similarity index."""
    cache_dir = _scan_cache_dir(scan_id)
    cache_dir.mkdir(parents=True, exist_ok=True)

    chunks_path = cache_dir / "chunks.json"
    chunks_path.write_text(
        json.dumps([c.to_dict() for c in chunks], indent=2),
        encoding="utf-8",
    )

    if not chunks:
        return 0

    vectors = _embedder.embed([c.content for c in chunks])
    dim = vectors.shape[1]
    index = faiss.IndexFlatIP(dim)  # Inner-product index on L2-normalized vectors == cosine similarity
    index.add(vectors)
    faiss.write_index(index, str(cache_dir / "index.faiss"))
    return len(chunks)


def rebuild_index_from_sources(scan_id: str, file_sources: list[tuple[str, str]]) -> int:
    """Rebuild FAISS index from stored database file snapshots after a cache miss or file edit."""
    parsed_files: list[ParsedFile] = []
    for file_path, content in file_sources:
        parsed = parse_single_source(file_path, content)
        if parsed is not None:
            parsed_files.append(parsed)
    chunks = chunk_parsed_files(parsed_files)
    return build_scan_index(scan_id, chunks)


def search_scan(
    scan_id: str,
    query: str,
    top_k: int = 5,
    fallback_sources: list[tuple[str, str]] | None = None,
) -> list[tuple[CodeChunk, float]]:
    """Query the FAISS index for top-k semantically relevant AST code chunks."""
    cache_dir = _scan_cache_dir(scan_id)
    index_path = cache_dir / "index.faiss"
    chunks_path = cache_dir / "chunks.json"

    # Recover seamlessly if ephemeral cloud disk wiped .audit_cache after container restart
    if (not index_path.exists() or not chunks_path.exists()) and fallback_sources:
        rebuild_index_from_sources(scan_id, fallback_sources)

    if not index_path.exists() or not chunks_path.exists():
        return []

    raw_chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    if not raw_chunks:
        return []

    chunks = [CodeChunk.from_dict(item) for item in raw_chunks]
    index = faiss.read_index(str(index_path))

    query_vec = _embedder.embed([query])
    if query_vec.shape[1] != index.d:  # Rebuild if embedder dimension changed between runs
        if fallback_sources:
            rebuild_index_from_sources(scan_id, fallback_sources)
            index = faiss.read_index(str(index_path))
            query_vec = _embedder.embed([query])
        else:
            return []

    k = min(top_k, len(chunks))
    scores, indices = index.search(query_vec, k)  # Perform top-k similarity search
    results: list[tuple[CodeChunk, float]] = []
    for score, idx in zip(scores[0], indices[0]):
        if 0 <= idx < len(chunks):
            results.append((chunks[idx], float(score)))
    return results
