"""Admin: content review. Every endpoint needs X-Admin-Token."""

from typing import Literal

from fastapi import APIRouter, Depends, Response

from app.auth import DB, require_admin
from app.routes.community import photo_response
from app.schemas import AdminItemOut, AdminListOut, AdminPut, AgentOut, FlaggedOut, JobStatus, Kind, TopicOut, VideoIn
from app.errors import invalid_request, wrong_state_error
from app.services import agent, community, lessons, pipeline, youtube

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/content", response_model=AdminListOut)
def list_items() -> AdminListOut:
    items = [pipeline.admin_out(i) for kind in lessons.KINDS for i in lessons.all_items(kind)]
    return AdminListOut(items=items, topics=[TopicOut(slug=t["slug"], title=t["title"]) for t in pipeline.topics()])


@router.post("/lessons/{slug}/draft", status_code=202, response_model=JobStatus)
def draft(slug: str) -> JobStatus:
    pipeline.start_draft(slug)
    return JobStatus(status="drafting")


@router.put("/content/{kind}/{slug}", response_model=AdminItemOut)
def edit(kind: Kind, slug: str, payload: AdminPut) -> AdminItemOut:
    lessons.check_slug(kind, slug)
    return pipeline.admin_out(pipeline.edit(kind, slug, payload))


@router.post("/content/{kind}/{slug}/approve", status_code=202, response_model=JobStatus)
def approve(kind: Kind, slug: str) -> JobStatus:
    lessons.check_slug(kind, slug)
    pipeline.approve(kind, slug)
    return JobStatus(status="translating")


@router.post("/content/{kind}/{slug}/publish", status_code=202, response_model=JobStatus)
def publish(kind: Kind, slug: str) -> JobStatus:
    lessons.check_slug(kind, slug)
    pipeline.publish(kind, slug)
    return JobStatus(status="recording")


@router.put("/content/{kind}/{slug}/video", response_model=AdminItemOut)
def set_video(kind: Kind, slug: str, payload: VideoIn) -> AdminItemOut:
    """A pasted YouTube link, or null to remove the video."""
    lessons.check_slug(kind, slug)
    video = None
    if payload.url:
        video_id = youtube.video_id(payload.url)
        if video_id is None:
            raise invalid_request("Not a YouTube video link")
        video = {"id": video_id, "title": pipeline.load_or_404(kind, slug)["english"]["title"], "channel": ""}
    return pipeline.admin_out(pipeline.set_video(kind, slug, video))


@router.get("/agent", response_model=AgentOut)
def agent_status() -> dict:
    return agent.status()


@router.post("/agent/run", status_code=202, response_model=AgentOut)
def agent_run() -> dict:
    if agent.status()["running"]:
        raise wrong_state_error("The agent is already running")
    pipeline.run_job(agent.run)
    return agent.status()


@router.get("/reports", response_model=list[FlaggedOut])
def reports(db: DB) -> list[FlaggedOut]:
    return community.flagged(db)


@router.get("/photos/{photo_id}", response_class=Response)
def photo(photo_id: str, db: DB) -> Response:
    return photo_response(community.photo(db, None, photo_id))


@router.post("/reports/{kind}/{target_id}/{action}", status_code=204)
def moderate(kind: Literal["post", "comment"], target_id: str, action: Literal["keep", "remove"], db: DB) -> Response:
    community.moderate(db, kind, target_id, keep=action == "keep")
    return Response(status_code=204)
