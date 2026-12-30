from app.models import CourseMaterial as Chunk
from app.repositories import rag as repo
from app.schemas.materials import Hit, SearchResult
from app.services.rag import embedding, lexical, rerank
from app.services.rag.fusion import fuse


def search(db, scope, question):
    db.commit()
    words = list(dict.fromkeys(lexical.terms(question)))[:80]
    vector = embedding.encode([question], query=True)[0]
    repo.verify(db, scope)
    semantic = repo.semantic(db, scope, vector)
    keyword = repo.keywords(db, scope, words)
    ranks = fuse(list(semantic), list(keyword))
    rows = {
        row[0].id: row
        for row in db.execute(
            repo.visible(scope).where(Chunk.id.in_([cid for cid, _ in ranks]))
        )
    }
    seen = set()
    hits = []
    for cid, score in ranks:
        if cid not in rows:
            continue
        chunk, number, count = rows[cid]
        key = (chunk.version_id, chunk.content_hash)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            Hit(
                chunk_id=cid,
                version_id=chunk.version_id,
                version=number,
                title=chunk.title,
                content=chunk.content,
                locator=chunk.locator,
                semantic_rank=list(semantic).index(cid) + 1
                if cid in semantic
                else None,
                keyword_rank=list(keyword).index(cid) + 1 if cid in keyword else None,
                similarity=semantic.get(cid),
                keyword_score=keyword.get(cid),
                rrf=score,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                chunk_count=count,
            )
        )
        if len(hits) == 10:
            break
    repo.verify(db, scope, [h.chunk_id for h in hits])
    db.commit()
    result = SearchResult(terms=words, hits=hits)
    try:
        scores = rerank.score(question, [h.content for h in hits])
    except embedding.ModelUnavailable:
        result.warning = "重排服务暂不可用，仅提供检索线索"
    else:
        for hit, score in zip(hits, scores, strict=True):
            hit.logit = score
        hits.sort(key=lambda h: -h.logit)
        selected = []
        for hit in hits:
            if hit.logit < 0:
                continue
            if len(selected) == 4:
                hit.reason = "已选足 4 条证据"
            elif any(
                p.version_id == hit.version_id
                and max(p.start_char, hit.start_char) < min(p.end_char, hit.end_char)
                for p in selected
            ):
                hit.reason = "与更相关的段落重叠"
            else:
                hit.selected = True
                hit.reason = "相关且不重复"
                selected.append(hit)
        result.hits = hits
    repo.verify(db, scope, [h.chunk_id for h in hits])
    db.commit()
    return result
