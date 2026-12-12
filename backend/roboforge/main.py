"""FastAPI app."""

from fastapi import FastAPI, Response
from sqlalchemy import text

from .api import ask, dashboard, imports, incidents, live, whatif
from .db import get_engine
from .flags import load_flags

app = FastAPI(title="RoboForge", version="0.0.1", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(imports.router)
app.include_router(dashboard.router)
app.include_router(imports.embed_router)
app.include_router(incidents.router)
app.include_router(whatif.router)
app.include_router(live.activity_router)
app.include_router(live.overview_router)
app.include_router(ask.router)


@app.get("/api/health")
def health(response: Response) -> dict:
    db: dict = {"ok": False}
    try:
        with get_engine().connect() as conn:
            db["server"] = conn.execute(text("select version()")).scalar_one().split(",")[0]
            db["pgvector"] = conn.execute(
                text("select extversion from pg_extension where extname = 'vector'")
            ).scalar_one_or_none()
            db["ok"] = True
    except Exception as exc:  # health must report, not crash
        db["error"] = type(exc).__name__
    if not db["ok"]:
        response.status_code = 503
    return {"status": "ok" if db["ok"] else "degraded", "db": db, "flags": load_flags()}
