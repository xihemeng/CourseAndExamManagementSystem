"""Use the same dictionary and identifier aliases for queries and documents."""

import re
import logging
from functools import lru_cache

PROFILE = "jieba-0.42.1-simple-v1"
PARTS = re.compile(r"[a-zA-Z0-9_]+(?:[.-][a-zA-Z0-9_]+)*|[\u3400-\u9fff]+")
STOP = set(
    "的 了 和 是 什么 怎么 为什么 如何 吗 呢 在 会 一下 我 请 说 讲解 换成 有 不 没 还".split()
)


@lru_cache(maxsize=1)
def dictionary():
    import jieba

    jieba.setLogLevel(logging.WARNING)
    return jieba.Tokenizer()


def terms(value: str) -> list[str]:
    results = []
    for word in PARTS.findall(value.lower()):
        if word.isascii():
            results.append(word)
            if "." in word or "-" in word:
                results.extend(re.split(r"[.-]", word))
        else:
            results.extend(
                t for t in dictionary().cut_for_search(word) if t not in STOP
            )
    return [w for w in results if len(w) <= 100]
