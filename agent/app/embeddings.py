"""Turns text into 384 numbers with all-MiniLM-L6-v2: the same model the Node.js app used for the policy vectors."""
import asyncio
from functools import lru_cache

from fastembed import TextEmbedding


@lru_cache  # load the model once (it's downloaded on first use, about 90 MB)
def _model() -> TextEmbedding:
    return TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")


def _embed(text: str) -> list[float]:
    return [float(x) for x in next(iter(_model().embed([text])))]


async def embed(text: str) -> list[float]:
    # Embedding is CPU work, so run it in a thread and keep the server free for other requests.
    return await asyncio.to_thread(_embed, text)


def to_pgvector(vector: list[float]) -> str:
    """pgvector's text format: [0.1,0.2,...]"""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"