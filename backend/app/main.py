from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import API_PREFIX
from app.api.accounts import router as account_router
from app.api.analysis import router as analysis_router
from app.api.assignments import router as assignment_router
from app.api.auth import router as auth_router
from app.api.courses import router as course_router
from app.api.materials import router as materials_router
from app.api.qa import router as qa_router
from app.api.submissions import router as submission_router
from app.core.errors import (
    Conflict,
    DomainError,
    Forbidden,
    InvalidInput,
    NotFound,
    Unauthorized,
    UnknownClass,
    UsernameTaken,
)
from app.schemas.auth import ErrorResponse
from app.services.rag import config, worker
from app.services.rag.embedding import ModelUnavailable
from app.services.rag.limits import RateLimited

ERROR_STATUS = {
    RateLimited: 429,
    UnknownClass: 400,
    InvalidInput: 400,
    Unauthorized: 401,
    Forbidden: 403,
    NotFound: 404,
    UsernameTaken: 409,
    Conflict: 409,
}


async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
    code = ERROR_STATUS[type(exc)]
    headers = {"WWW-Authenticate": "Bearer"} if code == 401 else None
    return JSONResponse({"detail": str(exc)}, status_code=code, headers=headers)


async def invalid_request(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Never echo Pydantic's raw input, which can contain a password.
    error = exc.errors()[0]
    field = error["loc"][-1]
    if error["type"] == "extra_forbidden":
        message = "请求包含不允许提交的字段"
    elif field == "password":
        message = "请提供非空密码，不能含空字符或超过 72 个 UTF-8 字节"
    elif field == "new_password":
        message = (
            "新密码去除首尾空白后至少 8 个字符，不能含空字符或超过 72 个 UTF-8 字节"
        )
    elif "answers" in error["loc"]:
        message = "answers 应为包含 question_id 和 answer_text 的 JSON 数组"
    elif field in {"score", "max_score"}:
        message = "请检查分值，最多保留两位小数，满分须大于零，得分不能为负"
    elif field in {"starts_at", "ends_at"}:
        message = "请填写带时区的日期和时间"
    elif field in {"username", "name", "class_code"}:
        message = f"请检查字段 {field} 的值和长度"
    else:
        message = "请求参数格式有误"
    return JSONResponse({"detail": message}, status_code=422)


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": "服务器内部错误"}, status_code=500)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = worker.start() if config.rag_enabled and config.app_env != "test" else None
    try:
        yield
    finally:
        if stop:
            stop.set()


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="课程与考试管理系统",
        version="1.0",
        description="点击 Authorize 登录。切换师生账号前请先 Logout。所有日期时间均需包含时区。",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_exception_handler(DomainError, domain_error)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(Exception, unexpected_error)

    @app.exception_handler(ModelUnavailable)
    async def missing_model(request: Request, exc: ModelUnavailable):
        return JSONResponse(
            {"detail": "课程检索模型未就绪，请检查模型目录和推理依赖"}, status_code=503
        )

    @app.middleware("http")
    async def private_materials(request: Request, call_next):
        response = await call_next(request)
        if "/qa/" in request.url.path or "/materials" in request.url.path:
            response.headers["Cache-Control"] = "no-store"
        return response

    app.include_router(
        auth_router, prefix=API_PREFIX, responses={422: {"model": ErrorResponse}}
    )
    for router in (
        account_router,
        course_router,
        assignment_router,
        submission_router,
        analysis_router,
        materials_router,
        qa_router,
    ):
        app.include_router(
            router,
            prefix=API_PREFIX,
            responses={
                code: {"model": ErrorResponse}
                for code in (400, 401, 403, 404, 409, 422)
            },
        )
    return app


app = create_app()
