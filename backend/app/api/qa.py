import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.sse import EventSourceResponse
from starlette.concurrency import run_in_threadpool

from app.api.deps import Database, Participant, Student, oauth2_scheme
from app.api.materials import enabled
from app.core.config import DEMO_DATABASE
from app.db.session import engine
from app.schemas.qa import Answer, Ask, Capabilities, Citation, ConversationInfo
from app.services.rag import config, qa

router = APIRouter(tags=["课程答疑"])


@router.get("/qa/capabilities")
def capabilities(user: Participant) -> Capabilities:
    return Capabilities(
        enabled=config.rag_enabled,
        demo=engine.url.database == DEMO_DATABASE,
        mode=config.rag_llm_mode,
        external=config.rag_allow_external,
        retriever=config.rag_retriever,
    )


business = APIRouter(dependencies=[Depends(enabled)])


@business.get("/courses/{course_id}/qa/conversations")
def conversations(
    db: Database, user: Student, course_id: int
) -> list[ConversationInfo]:
    return qa.chats(db, user.id, course_id)


@business.post("/courses/{course_id}/qa/conversations", status_code=201)
def new_conversation(db: Database, user: Student, course_id: int) -> ConversationInfo:
    return qa.create(db, user.id, course_id)


@business.get("/qa/conversations/{cid}/turns")
def turns(
    db: Database, user: Student, cid: int, client_request_id: str | None = None
) -> list[Answer]:
    return qa.history(db, user.id, cid, client_request_id)


@business.delete("/qa/conversations/{cid}", status_code=204)
def remove(db: Database, user: Student, cid: int):
    qa.remove(db, user.id, cid)


@business.get("/qa/turns/{tid}/sources/{slot}")
def source(db: Database, user: Student, tid: int, slot: str) -> Citation:
    return qa.source(db, user.id, tid, slot)


async def stream(job):
    async for event, value in qa.events(job):
        yield f"event: {event}\ndata: {json.dumps(value, ensure_ascii=False)}\n\n".encode()


@business.post(
    "/qa/ask",
    response_model=Answer,
    responses={
        200: {"content": {"text/event-stream": {}}},
        429: {"description": "超过提问频率上限"},
    },
)
async def ask(
    db: Database,
    user: Student,
    token: Annotated[str, Depends(oauth2_scheme)],
    data: Ask,
):
    job = await run_in_threadpool(qa.begin, db, user.id, token, data)
    if data.stream:
        return EventSourceResponse(
            stream(job),
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
    result = None
    async for event, value in qa.events(job):
        if event == "error":
            raise HTTPException(503, detail=value["message"])
        if event == "done":
            result = value
    return result


router.include_router(business)
