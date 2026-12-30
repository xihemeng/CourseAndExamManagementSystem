from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import API_PREFIX
from app.api.auth import router as auth_router
from app.core.errors import DomainError, Forbidden, Unauthorized, UnknownClass, UsernameTaken
from app.schemas.auth import ErrorResponse

ERROR_STATUS = {UnknownClass: 400, Unauthorized: 401, Forbidden: 403, UsernameTaken: 409}


async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
    code = ERROR_STATUS[type(exc)]
    headers = {"WWW-Authenticate": "Bearer"} if code == 401 else None
    return JSONResponse({"detail": str(exc)}, status_code=code, headers=headers)


async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Never echo Pydantic's raw input, which can contain a password.
    error = exc.errors()[0]
    field = error["loc"][-1]
    if error["type"] == "extra_forbidden":
        message = "请求包含不允许提交的字段"
    elif field == "password":
        message = "请提供非空密码，不能含空字符或超过 72 个 UTF-8 字节"
    elif field in {"username", "name", "class_code"}:
        message = f"请检查字段 {field} 的值和长度"
    else:
        message = "请求参数格式有误"
    return JSONResponse({"detail": message}, status_code=422)


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": "服务器内部错误"}, status_code=500)


def create_app() -> FastAPI:
    app = FastAPI(
        title="课程与考试管理系统",
        version="1.0",
        description="点击 Authorize，输入账号和密码后，可调用个人信息接口。",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_exception_handler(DomainError, domain_error)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(Exception, unexpected_error)
    app.include_router(auth_router, prefix=API_PREFIX, responses={422: {"model": ErrorResponse}})
    return app


app = create_app()
