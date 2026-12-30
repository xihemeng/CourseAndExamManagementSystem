def fuse(*rankings: list[int]) -> list[tuple[int, float]]:
    """Equal-weight reciprocal rank fusion with deterministic ties."""
    scores, best = {}, {}
    for branch in rankings:
        for rank, key in enumerate(dict.fromkeys(branch), start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (60 + rank)
            best[key] = min(best.get(key, rank), rank)
    return sorted(scores.items(), key=lambda row: (-row[1], best[row[0]], row[0]))
