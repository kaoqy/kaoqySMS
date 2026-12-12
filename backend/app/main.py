"""FastAPI 入口：路由挂载、静态资源、启动钩子。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import errors
from .config import settings
from .db import init_db, ping
from .routers import accounts, auth, numbers, orders, public
from .routers import settings as settings_router
from .routers import setup as setup_router
from .services.bootstrap import seed_admin_if_needed
from .services.instance import apply_to_settings

logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("kaoqysms")

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1) 实例密钥：无 env 也能跑，首次启动生成并落盘 /data/instance.json
    apply_to_settings()
    # 2) 建表（管理员交给 /setup 向导创建）
    init_db()
    seed_admin_if_needed()
    if ping():
        log.info("database ready: %s", settings.db_url)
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

errors.install(app)

API = "/api"
app.include_router(public.router, prefix=API + "/public", tags=["public"])
app.include_router(setup_router.router, prefix=API + "/public", tags=["setup"])
app.include_router(auth.router, prefix=API + "/admin", tags=["auth"])
app.include_router(accounts.router, prefix=API + "/admin", tags=["accounts"])
app.include_router(orders.router, prefix=API + "/admin", tags=["orders"])
app.include_router(numbers.router, prefix=API + "/admin", tags=["numbers"])
app.include_router(settings_router.router, prefix=API + "/admin", tags=["settings"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=500,
                        content={"ok": False, "error": {"code": "INTERNAL", "message": str(exc)}})


if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def spa_index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"ok": False, "error": {
                "code": "NOT_FOUND", "message": "not found"}})
        target = STATIC_DIR / full_path
        if target.is_file():
            return FileResponse(target)
        return FileResponse(STATIC_DIR / "index.html")
