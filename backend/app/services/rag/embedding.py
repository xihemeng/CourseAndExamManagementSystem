"""Local-only BGE inference. The deterministic test fixture uses a separate profile."""

import math
import re
from contextlib import contextmanager
from functools import lru_cache
from threading import Condition
from zlib import crc32

from app.core.config import ROOT
from app.core.errors import InvalidInput
from app.services.rag import config, lexical

ENCODER = "bge-base-zh-v1.5"
RERANKER = "bge-reranker-base"
INSTRUCTION = "为这个句子生成表示以用于检索相关文章："
_condition = Condition()
_busy = False
_waiting_queries = 0


class ModelUnavailable(Exception):
    pass


def profile() -> str:
    if config.rag_retriever == "mock":
        return "mock-768-v1"
    return "bge-base-zh-v1.5-f03589ce-cls-l2-qzh-512"


@contextmanager
def inference(query: bool):
    """One inference batch at a time. Yield between document batches to queries."""
    global _busy, _waiting_queries
    with _condition:
        _waiting_queries += int(query)
        try:
            if not _condition.wait_for(
                lambda: not _busy and (query or not _waiting_queries), timeout=90
            ):
                raise ModelUnavailable()
            _busy = True
        finally:
            _waiting_queries -= int(query)
    try:
        yield
    except (InvalidInput, ModelUnavailable):
        raise
    except Exception as exc:
        raise ModelUnavailable() from exc
    finally:
        with _condition:
            _busy = False
            _condition.notify_all()


def path(name):
    return ROOT / config.rag_model_dir / name


@lru_cache(maxsize=2)
def tokenizer(name):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(
        path(name), local_files_only=True, trust_remote_code=False, use_fast=True
    )


@lru_cache(maxsize=2)
def model(name):
    import torch
    from transformers import AutoModel, AutoModelForSequenceClassification

    device = config.rag_device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(min(4, torch.get_num_threads()))
    cls = AutoModel if name == ENCODER else AutoModelForSequenceClassification
    net = cls.from_pretrained(
        path(name), local_files_only=True, trust_remote_code=False, weights_only=True
    )
    if device == "cuda":
        net.half()
    return net.to(device).eval()


def offsets(value: str) -> list[tuple[int, int]]:
    if config.rag_retriever == "mock":
        return [m.span() for m in re.finditer(r"[a-zA-Z0-9_]+|[^\s]", value)]
    with inference(False):
        return tokenizer(ENCODER)(
            value, add_special_tokens=False, return_offsets_mapping=True, verbose=False
        )["offset_mapping"]


def normalize(values):
    norm = math.hypot(*values)
    if len(values) != 768 or not math.isfinite(norm) or norm == 0:
        raise ValueError("Invalid embedding")
    return [v / norm for v in values]


def mock_words(value):
    words = set(lexical.terms(value))
    words.update(re.findall(r"(?=([\u3400-\u9fff]{2}))", value))
    return {w for w in words if len(w) > 1 or w.isascii()}


def _fixture(value):
    vec = [0.0] * 768
    for word in mock_words(value) or {value}:
        vec[crc32(word.encode()) % 768] += 1.0
    return normalize(vec)


def encode(values: list[str], *, query=False) -> list[list[float]]:
    if not 1 <= len(values) <= 4:
        raise ValueError("Expected 1 to 4 inputs")
    if config.rag_retriever == "mock":
        return [_fixture(v) for v in values]
    with inference(query):
        import torch

        net = model(ENCODER)
        if query:
            values = [INSTRUCTION + value for value in values]
        tokens = tokenizer(ENCODER)(values, padding=True, return_tensors="pt").to(
            net.device
        )
        if tokens.input_ids.shape[1] > 512:
            raise InvalidInput("输入过长，请拆分问题或段落")
        with torch.inference_mode():
            cls = net(**tokens).last_hidden_state[:, 0].float()
            return [normalize(row) for row in cls.cpu().tolist()]
