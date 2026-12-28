"""Weekly report: GET /api/report."""

from fastapi import APIRouter

from app.auth import DB, CurrentUser
from app.schemas import ReportOut
from app.services import report as report_service

router = APIRouter(prefix="/api", tags=["report"])


@router.get("/report", response_model=ReportOut, response_model_by_alias=True)
def get_report(user: CurrentUser, db: DB) -> ReportOut:
    return report_service.report(db, user)
