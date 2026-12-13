"""业务政策研究工作台 · FastAPI 入口"""
import asyncio
import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from . import config, database
from .api.routes import router

database.init_db()

app = FastAPI(title="业务政策研究工作台", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(config.ALLOWED_ORIGINS),
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-TFA-Token"],
)

@app.middleware("http")
async def protect_api_writes(request: Request, call_next):
    if request.url.path.startswith("/api/") and (
        config.APP_ENV == "production" or request.method in {"POST", "PATCH", "DELETE"}
    ):
        token = config.API_TOKEN
        if config.APP_ENV == "production" or token:
            if not token or request.headers.get("X-TFA-Token") != token:
                return JSONResponse({"detail": "需要有效的 TFA API Token"}, status_code=401)
    return await call_next(request)

@app.middleware("http")
async def no_cache_frontend(request, call_next):
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith(("/js/", "/css/")):
        resp.headers["Cache-Control"] = "no-store, must-revalidate"
    return resp

app.include_router(router)

for sub in ("css", "js"):
    app.mount(f"/{sub}", StaticFiles(directory=os.path.join(config.STATIC_DIR, sub)), name=sub)


@app.on_event("startup")
async def startup():
    from . import config
    warnings_, errors = config.validate()
    for w in warnings_:
        print(f"[config] WARN: {w}")
    if errors:
        for e in errors:
            print(f"[config] ERROR: {e}")
        raise RuntimeError("配置校验失败，拒绝启动：" + "；".join(errors))
    from .data import seeds
    seeds.load_all()
    from .ingest import store
    store.seed_sources()
    from .ingest import runner
    app.state.accounting_refresh = asyncio.create_task(runner.refresh_accounting_periodically())


@app.on_event("shutdown")
async def shutdown():
    task = getattr(app.state, "accounting_refresh", None)
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@app.get("/")
def index():
    return FileResponse(os.path.join(config.STATIC_DIR, "index.html"))


@app.get("/favicon.ico")
def favicon():
    return FileResponse(os.path.join(config.STATIC_DIR, "favicon.svg"),
                        media_type="image/svg+xml")
