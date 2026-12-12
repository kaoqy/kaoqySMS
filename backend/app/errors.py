"""统一错误信封 {ok:false,error:{code,message}}。"""
from __future__ import annotations

from typing import NoReturn

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiFailure(HTTPException):
    def __init__(self, status: int, code: str, message: str,
                 headers: dict[str, str] | None = None):
        super().__init__(status_code=status, detail={"code": code, "message": message},
                         headers=headers)


def fail(status: int, code: str, message: str, *, headers: dict[str, str] | None = None) -> NoReturn:
    raise ApiFailure(status, code, message, headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiFailure)
    async def _api_failure(_: Request, exc: ApiFailure):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "ERROR",
                                                                 "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, headers=exc.headers,
                            content={"ok": False, "error": detail})

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {
            "code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}
        detail.setdefault("code", "ERROR")
        detail.setdefault("message", "")
        return JSONResponse(status_code=exc.status_code, headers=exc.headers,
                            content={"ok": False, "error": detail})

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={
            "ok": False,
            "error": {"code": "VALIDATION", "message": "; ".join(
                f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())},
        })
