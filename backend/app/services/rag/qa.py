"""Short database transactions before/after retrieval and before each stream event."""

import logging
import re
import time
from dataclasses import dataclass, field, replace
from datetime import timedelta

from anyio import CancelScope
from sqlalchemy import select, update, func, or_
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool

from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.models import (
    Conversation,
    Turn,
    TurnSource,
    User,
    CourseMaterial as Chunk,
    DocumentVersion as Version,
)
from app.repositories import rag as repo
from app.schemas.qa import Answer, Citation, ConversationInfo
from app.services import auth, common
from app.services.rag import (
    config,
    embedding,
    generation as gen,
    limits,
    parsing,
    retrieval,
)

log = logging.getLogger(__name__)
ACTIVE = ("pending", "streaming")
REPLACEMENT = re.compile(
    r"(?:那|如果)?(?:换成|改成|改用|换用|改为|替换为|如果用|如果是)\s*"
    r"([a-zA-Z_][a-zA-Z_0-9.]*)(?:\(\))?\s*(?:呢|会怎样|怎么样)?[？?]?"
)


def search_question(question, context):
    """A new identifier in a short follow-up should outrank the old example."""
    match = REPLACEMENT.fullmatch(question)
    if match:
        return match.group(1) + " 的用法"
    return context


def chats(db, student, course):
    repo.student_scope(db, student, course)
    return [
        ConversationInfo.model_validate(c)
        for c in db.scalars(
            select(Conversation)
            .filter_by(student_id=student, course_id=course, deleted_at=None)
            .order_by(Conversation.id.desc())
        )
    ]


def create(db, student, course):
    with common.transaction(db):
        repo.student_scope(db, student, course)
        chat = Conversation(student_id=student, course_id=course)
        db.add(chat)
        db.flush()
        return ConversationInfo.model_validate(chat)


def remove(db, student, cid):
    with common.transaction(db):
        chat = repo.conversation(db, student, cid, lock=True)
        repo.student_scope(db, student, chat.course_id)
        chat.deleted_at = common.now()
        db.execute(
            update(Turn)
            .where(Turn.conversation_id == cid, Turn.status.in_(ACTIVE))
            .values(status="cancelled", finished_at=common.now())
        )


def citation(slot, title, version, locator, content):
    return Citation(
        slot=slot, title=title, version=version, locator=locator, excerpt=content
    )


def read(db, scope, turn):
    base = dict(
        request_id=turn.client_request_id,
        turn_id=turn.id,
        conversation_id=turn.conversation_id,
    )
    try:
        if turn.kb_revision != scope.revision:
            raise Conflict()
        rows = repo.sources(db, scope, turn.id)
    except Conflict:
        return Answer(
            **base,
            question="",
            status="expired",
            answer="课程资料已更新，请重新提问。",
            citations=[],
        )
    return Answer(
        **base,
        question=turn.question,
        status=turn.result or turn.status,
        answer=turn.answer or "",
        input_tokens=turn.input_tokens,
        output_tokens=turn.output_tokens,
        citations=[
            citation(slot, c.title, v, c.locator, c.content)
            for c, v, _, slot, cited in rows
            if cited
        ],
    )


def history(db, student, cid, request_id):
    chat = repo.conversation(db, student, cid)
    scope = repo.student_scope(db, student, chat.course_id)
    query = select(Turn).where(Turn.conversation_id == cid).order_by(Turn.id.desc())
    if request_id:
        query = query.where(Turn.client_request_id == request_id)
    result = [read(db, scope, t) for t in db.scalars(query.limit(100))]
    repo.verify(db, scope)
    return result[::-1]


def source(db, student, tid, slot):
    turn = db.get(Turn, tid)
    if not turn:
        raise NotFound("引用不存在")
    chat = repo.conversation(db, student, turn.conversation_id)
    scope = repo.student_scope(db, student, chat.course_id)
    answer = read(db, scope, turn)
    if answer.status == "expired":
        raise Conflict("资料已更新，引用失效")
    for c in answer.citations:
        if c.slot == slot:
            repo.verify(db, scope)
            return c
    raise NotFound("引用不存在")


def contains_restricted(db, scope, value):
    # Compare pasted text in SQL without retrieving any unauthorized passages.
    pieces = [value[i : i + 10] for i in range(0, len(value) - 9, 5)]
    pieces.extend(
        re.findall(r"[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)+|[A-Za-z0-9_]{6,}", value)
    )
    if not pieces:
        return False
    return db.scalar(
        select(
            select(Chunk.id)
            .join(Version)
            .where(
                or_(
                    Chunk.course_id != scope.course,
                    Version.allow_external.is_(False),
                    Version.visibility != "published",
                    Version.target_class_id.is_not(None)
                    & (Version.target_class_id != scope.group),
                ),
                or_(*(func.strpos(Chunk.content, w) > 0 for w in pieces)),
            )
            .exists()
        )
    )


@dataclass
class Job:
    factory: sessionmaker
    token: str = field(repr=False)
    scope: repo.Scope
    chat: int
    turn: int
    request: str
    question: str
    query: str
    generate: bool
    lease: limits.Lease
    started: float = field(default_factory=time.monotonic)
    hits: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    replay: Answer | None = None

    def check(self, db, *, lock=False):
        user = auth.current_user(db, self.token)
        if (
            user.id != self.scope.student
            or user.role != "student"
            or user.must_change_password
        ):
            raise Forbidden("访问权限已变化")
        repo.conversation(db, user.id, self.chat, self.scope.course, lock=lock)
        if repo.student_scope(db, user.id, self.scope.course).group != self.scope.group:
            raise Forbidden("选课班级已变化")
        repo.verify(db, self.scope, [hit.chunk_id for hit in self.hits])
        turn = db.get(Turn, self.turn, with_for_update=lock)
        if not turn or (not self.replay and turn.status not in ACTIVE):
            raise Conflict("提问已结束")
        return turn

    def verify(self):
        with self.factory() as db:
            self.check(db)

    def retrieve(self):
        lookup = search_question(self.question, self.query)
        with self.factory() as db:
            self.check(db)
            if self.generate:
                online = replace(self.scope, external=True)
                result = retrieval.search(db, online, lookup)
                if not result.warning:
                    body, selected = gen.payload(
                        self.query, [h for h in result.hits if h.selected]
                    )
                    if body:
                        self.scope = online
                        self.hits = selected
                        self.check(db)
                        if config.rag_llm_mode == "mock" or limits.reserve(self.lease):
                            return body, "answered", ""
                        return None, "sources_only", gen.SERVICE
            result = retrieval.search(db, self.scope, lookup)
            if result.warning:
                self.hits = result.hits[:4]
                return None, "sources_only", result.warning
            self.hits = [h for h in result.hits if h.selected]
            if not self.hits:
                return None, "insufficient_evidence", gen.INSUFFICIENT
            if gen.EXAM.search(self.question):
                return (
                    None,
                    "sources_only",
                    "请先从讲义中找到相关概念，列出已知条件，尝试自己推导下一步。",
                )
            return None, "sources_only", gen.LOCAL

    def streaming(self):
        with self.factory.begin() as db:
            self.check(db, lock=True).status = "streaming"

    def finish(self, status, text, cited):
        with self.factory.begin() as db:
            turn = self.check(db, lock=True)
            turn.answer = text
            turn.status = "completed"
            turn.result = status
            turn.finished_at = common.now()
            turn.elapsed_ms = int((time.monotonic() - self.started) * 1000)
            turn.model = (
                ("mock" if config.rag_llm_mode == "mock" else config.llm_model)
                if self.scope.external
                else None
            )
            turn.input_tokens = self.usage.get("prompt_tokens")
            turn.output_tokens = self.usage.get("completion_tokens")
            for i, hit in enumerate(self.hits, 1):
                slot = f"S{i}"
                db.add(
                    TurnSource(
                        turn_id=self.turn,
                        course_id=self.scope.course,
                        chunk_id=hit.chunk_id,
                        slot=slot,
                        cited=slot in cited,
                    )
                )
            db.flush()
            return read(db, self.scope, turn)

    def close(self, status):
        try:
            if not self.replay and status:
                with self.factory.begin() as db:
                    db.execute(
                        update(Turn)
                        .where(Turn.id == self.turn, Turn.status.in_(ACTIVE))
                        .values(status=status, finished_at=common.now())
                    )
        finally:
            self.lease.release()


def begin(db, student, token, data):
    scope = repo.student_scope(db, student, data.course_id)
    question = parsing.PERSONAL.sub("（已隐去）", data.question)
    person = db.get(User, student)
    for identifier in (person.username, person.name):
        if len(identifier) > 1:
            question = re.sub(re.escape(identifier), "（已隐去）", question, flags=re.I)
    generate = config.rag_llm_mode == "mock" or (
        config.rag_llm_mode == "online"
        and config.rag_allow_external
        and config.llm_api_key.get_secret_value()
        and config.rag_retriever == "bge"
    )
    factory = sessionmaker(bind=db.get_bind(), join_transaction_mode="create_savepoint")
    lease = limits.Lease("", data.client_request_id)
    try:
        if data.conversation_id:
            chat = repo.conversation(
                db, student, data.conversation_id, data.course_id, lock=True
            )
        else:
            chat = Conversation(student_id=student, course_id=data.course_id)
            db.add(chat)
            db.flush()
        cid = chat.id
        prior = db.scalar(
            select(Turn).filter_by(
                conversation_id=cid, client_request_id=data.client_request_id
            )
        )
        if prior:
            if prior.question != question or prior.status in ACTIVE:
                raise Conflict("请求号已使用，请查询本会话历史")
            answer = read(db, scope, prior)
            job = Job(
                factory,
                token,
                scope,
                cid,
                prior.id,
                data.client_request_id,
                question,
                question,
                False,
                lease,
                replay=answer,
            )
            db.commit()
            return job
        db.execute(
            update(Turn)
            .where(
                Turn.conversation_id == cid,
                Turn.status.in_(ACTIVE),
                Turn.created_at < common.now() - timedelta(minutes=10),
            )
            .values(status="failed", finished_at=common.now())
        )
        if db.scalar(
            select(Turn.id).where(Turn.conversation_id == cid, Turn.status.in_(ACTIVE))
        ):
            raise Conflict("请等待当前回答结束")
        generate = bool(
            generate
            and question == data.question
            and gen.safe(question)
            and not contains_restricted(db, scope, question)
        )
        query = question
        if parsing.FOLLOW_UP.search(question) or REPLACEMENT.fullmatch(question):
            previous = db.scalars(
                select(Turn)
                .filter_by(
                    conversation_id=cid, status="completed", kb_revision=scope.revision
                )
                .where(Turn.result.in_(("answered", "sources_only")))
                .order_by(Turn.id.desc())
                .limit(2)
            )
            for old in previous:
                if read(db, scope, old).status == "expired":
                    continue
                if (
                    old.result != "answered"
                    or not gen.safe(old.question)
                    or contains_restricted(db, scope, old.question)
                ):
                    generate = False
                query = (query + "\n前文问题：" + old.question)[:420]
        lease = limits.acquire(student, scope.course, cid, data.client_request_id)
        turn = Turn(
            conversation_id=cid,
            course_id=scope.course,
            client_request_id=data.client_request_id,
            question=question,
            kb_revision=scope.revision,
        )
        db.add(turn)
        db.flush()
        job = Job(
            factory,
            token,
            scope,
            cid,
            turn.id,
            data.client_request_id,
            question,
            query,
            generate,
            lease,
        )
        db.commit()
        return job
    except Exception:
        db.rollback()
        lease.release()
        raise


async def events(job):
    failure = "cancelled"
    try:
        yield (
            "meta",
            {
                "version": 1,
                "request_id": job.request,
                "conversation_id": job.chat,
                "turn_id": job.turn,
            },
        )
        if job.replay:
            await run_in_threadpool(job.verify)
            yield "done", job.replay.model_dump()
            return
        body, status, text = await run_in_threadpool(job.retrieve)
        await run_in_threadpool(job.streaming)
        cited = set()
        if body:
            try:
                async for line, slots in gen.paragraphs(body, len(job.hits), job.usage):
                    await run_in_threadpool(job.verify)
                    if not slots:
                        status = "insufficient_evidence"
                    delta = ("\n" if text else "") + line
                    text += delta
                    cited.update(slots)
                    yield "delta", {"seq": text.count("\n") + 1, "text": delta}
            except DomainError:
                raise
            except Exception:
                if text:
                    raise gen.GenerationError() from None
                status, text = "sources_only", gen.SERVICE
        if status == "sources_only":
            cited = {f"S{i + 1}" for i in range(len(job.hits))}
        for slot in sorted(cited):
            await run_in_threadpool(job.verify)
            hit = job.hits[int(slot[1:]) - 1]
            yield (
                "citation",
                {
                    "slot": slot,
                    "title": hit.title,
                    "version": hit.version,
                    "locator": hit.locator,
                },
            )
        answer = await run_in_threadpool(job.finish, status, text, cited)
        failure = None
        yield "done", answer.model_dump()
    except Exception as exc:
        failure = "failed"
        log.warning("RAG response interrupted: %s", type(exc).__name__)
        message = "答疑服务暂不可用，请稍后重试"
        if isinstance(exc, DomainError):
            message = str(exc)
        if isinstance(exc, embedding.ModelUnavailable):
            message = "课程检索模型未就绪，请联系教师检查模型配置"
        yield (
            "error",
            {"code": type(exc).__name__, "message": message, "retryable": True},
        )
    finally:
        with CancelScope(shield=True):
            await run_in_threadpool(job.close, failure)
