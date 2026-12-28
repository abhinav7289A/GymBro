"""GymBro API."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException
from starlette.routing import Match

from app.config import BACKEND_DIR, settings
from app.db import create_tables
from app.errors import install_error_handlers, not_found
from app.routes import account, admin, checkins, community, content, food, home, report, sankalp, session, voice, workouts
from app.services import agent, pipeline

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gymbro")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    create_tables()
    pipeline.startup()
    if settings.daily_agent:
        agent.start_schedule()
    if not settings.sarvam_api_key:
        log.warning("SARVAM_API_KEY is not set. AI features will fail until it is.")
    if not settings.admin_token:
        log.warning("ADMIN_TOKEN is not set. All admin requests will be refused.")
    yield


app = FastAPI(
    title="GymBro API",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
install_error_handlers(app)
app.include_router(session.router)
app.include_router(account.router)
app.include_router(voice.router)
app.include_router(workouts.router)
app.include_router(checkins.router)
app.include_router(sankalp.router)
app.include_router(food.router)
app.include_router(home.router)
app.include_router(content.router)
app.include_router(admin.router)
app.include_router(report.router)
app.include_router(community.router)


@app.get("/healthz", tags=["health"])
def healthz() -> dict:
    return {"ok": True}


FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


def install_frontend(target: FastAPI, dist: Path) -> None:
    """Serve the built frontend. Unknown /api paths stay JSON 404s; other paths get index.html."""
    if not (dist / "index.html").is_file():
        return  # no build: the API still runs
    root = dist.resolve()
    api_routes = list(target.router.routes)

    @target.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
                      include_in_schema=False)
    def frontend(path: str, request: Request) -> FileResponse:
        if any(r.matches(request.scope)[0] == Match.PARTIAL for r in api_routes):
            raise HTTPException(405, "Method not allowed")  # the path exists, with another method
        if path == "api" or path.startswith("api/") or request.method not in ("GET", "HEAD"):
            raise not_found()
        file = (root / path).resolve()
        if path and file.is_file() and root in file.parents:
            return FileResponse(file)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


install_frontend(app, FRONTEND_DIST)
