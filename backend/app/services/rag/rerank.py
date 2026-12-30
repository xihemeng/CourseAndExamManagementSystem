import math

from app.core.errors import InvalidInput
from app.services.rag import config
from app.services.rag.embedding import (
    RERANKER,
    ModelUnavailable,
    inference,
    mock_words,
    model,
    tokenizer,
)


def score(question: str, passages: list[str]) -> list[float]:
    if config.rag_retriever == "mock":
        words = mock_words(question)
        return [float(len(words & mock_words(p))) - 0.5 for p in passages]
    scores = []
    for i in range(0, len(passages), 4):
        with inference(True):
            import torch

            tok, net = tokenizer(RERANKER), model(RERANKER)
            if len(tok.encode(question)) > 480:
                raise InvalidInput("问题太长，请拆分提问")
            batch = passages[i : i + 4]
            tokens = tok(
                [question] * len(batch),
                batch,
                padding=True,
                truncation="only_second",
                max_length=512,
                return_tensors="pt",
            ).to(net.device)
            with torch.inference_mode():
                scores.extend(net(**tokens).logits.float().reshape(-1).cpu().tolist())
    if not all(math.isfinite(s) for s in scores):
        raise ModelUnavailable()
    return scores
