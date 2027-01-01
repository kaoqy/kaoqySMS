"""FastAPI 入口：路由挂载、静态资源、启动钩子。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import errors
from .config import settings
from .db import init_db, ping
from .providers import ApiError
from .routers import (
    accounts,
    auth,
    mcp,
    numbers,
    ops,
    orders,
    providers,
    proxies,
    public,
    redeem,
    site,
    site_keys,
    users,
)
from .routers import settings as settings_router
from .routers import setup as setup_router
from .services.bootstrap import seed_admin_if_needed
from .services.instance import apply_to_settings

logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("kaoqysms")

STATIC_DIR = Path(__file__).resolve().parent / "static"
# Vite 构建出的 /assets/* 文件名带内容哈希：可长缓存；index.html 与其余入口文件
# 必须每次重新验证，否则发版后浏览器会一直拿旧壳去请求已经删除的旧 chunk。
ASSET_CACHE = "public, max-age=31536000, immutable"
SHELL_CACHE = "no-cache"


class _HashedAssets(StaticFiles):
    """沿用 StaticFiles 的路径校验与 404 语义，只给成功响应补长缓存头。"""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = ASSET_CACHE
        return response


def _not_found_json() -> JSONResponse:
    return JSONResponse(status_code=404, content={"ok": False, "error": {
        "code": "NOT_FOUND", "message": "not found"}})


def _index_response() -> Response:
    index = STATIC_DIR / "index.html"
    if not index.is_file():
        return _not_found_json()
    return FileResponse(index, headers={"Cache-Control": SHELL_CACHE})


def _spa_response(full_path: str) -> Response:
    if full_path.startswith("api/"):
        return _not_found_json()
    target = (STATIC_DIR / full_path).resolve()
    if not target.is_relative_to(STATIC_DIR.resolve()):
        return _not_found_json()
    if target.is_file():
        return FileResponse(target, headers={"Cache-Control": SHELL_CACHE})
    return _index_response()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1) 实例密钥：无 env 也能跑，首次启动生成并落盘 /data/instance.json
    apply_to_settings()
    # 2) 建表（管理员交给 /setup 向导创建）
    init_db()
    seed_admin_if_needed()
    if ping():
        log.info("database ready")
    from .jobs import start_scheduler, stop_scheduler

    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(title=settings.app_name, version=settings.app_version,
              lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)

@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path.startswith(("/api/admin/", "/api/site/", "/api/mcp")):
        response.headers["Cache-Control"] = "no-store"
    return response


errors.install(app)

API = "/api"
app.include_router(public.router, prefix=API + "/public", tags=["public"])
app.include_router(setup_router.router, prefix=API + "/public", tags=["setup"])
app.include_router(auth.router, prefix=API + "/admin", tags=["auth"])
app.include_router(site.router, prefix=API + "/site", tags=["site"])
app.include_router(site_keys.site_router, prefix=API + "/site", tags=["site"])
app.include_router(mcp.router, prefix=API, tags=["mcp"])
app.include_router(users.router, prefix=API + "/admin", tags=["users"])
app.include_router(site_keys.admin_router, prefix=API + "/admin", tags=["users"])
app.include_router(redeem.router, prefix=API + "/admin", tags=["redeem"])
app.include_router(accounts.router, prefix=API + "/admin", tags=["accounts"])
app.include_router(providers.router, prefix=API + "/admin", tags=["providers"])
app.include_router(proxies.router, prefix=API + "/admin", tags=["proxies"])
app.include_router(orders.router, prefix=API + "/admin", tags=["orders"])
app.include_router(numbers.router, prefix=API + "/admin", tags=["numbers"])
app.include_router(settings_router.router, prefix=API + "/admin", tags=["settings"])
app.include_router(ops.router, prefix=API + "/admin", tags=["ops"])


@app.exception_handler(ApiError)
async def upstream_failure(_: Request, exc: ApiError):
    headers = {"Cache-Control": "no-store"}
    limited = str(exc.code) == "429"
    if limited and exc.retry_after is not None:
        headers["Retry-After"] = str(exc.retry_after)
    plugin_codes = {"UNKNOWN_PROVIDER": 422, "PROVIDER_UNSUPPORTED": 422,
                    "PROVIDER_DISABLED": 409}
    if str(exc.code) in plugin_codes:
        return JSONResponse(status_code=plugin_codes[str(exc.code)], headers=headers,
                            content={"ok": False, "error": {
                                "code": str(exc.code), "message": exc.message}})
    code = str(exc.code) if str(exc.code).startswith("PROXY_") else ("RATE_LIMITED" if limited else "UPSTREAM_ERROR")
    message = exc.message if code.startswith("PROXY_") else ("上游限流，请稍后重试" if limited else "上游请求暂未成功")
    return JSONResponse(status_code=429 if limited else 502, headers=headers,
                        content={"ok": False, "error": {"code": code, "message": message}})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s (%s)", request.url.path, type(exc).__name__)
    return JSONResponse(status_code=500, headers={"Cache-Control": "no-store"},
                        content={"ok": False, "error": {"code": "INTERNAL", "message": "服务器暂时无法处理请求"}})


if STATIC_DIR.exists():
    app.mount("/assets", _HashedAssets(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def spa_index():
        return _index_response()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        return _spa_response(full_path)
