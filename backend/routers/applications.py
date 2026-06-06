"""
Applications router — Application tracking endpoints.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlmodel import Session, select

from agents.tracker import TrackerAgent
from database import get_session
from models import Application, Job

router = APIRouter(prefix="/api/applications", tags=["applications"])


class StatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = ""


@router.get("")
def list_applications(
    status: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    session: Session = Depends(get_session),
):
    """List all applications."""
    query = select(Application)
    if status:
        query = query.where(Application.status == status)
    query = query.order_by(Application.applied_at.desc()).limit(limit)

    apps = session.exec(query).all()

    result = []
    for app in apps:
        job = session.get(Job, app.job_id)
        result.append({
            "id": app.id,
            "job_id": app.job_id,
            "company": job.company if job else "Unknown",
            "role": job.title if job else "Unknown",
            "company_batch": job.company_batch if job else "",
            "location": job.location if job else "",
            "status": app.status,
            "message_sent": app.message_sent,
            "applied_at": app.applied_at.isoformat() if app.applied_at else "",
            "response_received_at": app.response_received_at.isoformat() if app.response_received_at else None,
            "notes": app.notes,
            "company_response": app.company_response,
        })

    return {"applications": result, "total": len(result)}


@router.get("/{app_id}")
def get_application(app_id: int, session: Session = Depends(get_session)):
    """Get a single application by ID."""
    app = session.get(Application, app_id)
    if not app:
        return {"error": "Application not found"}, 404

    job = session.get(Job, app.job_id)

    return {
        "id": app.id,
        "job_id": app.job_id,
        "company": job.company if job else "Unknown",
        "role": job.title if job else "Unknown",
        "status": app.status,
        "message_sent": app.message_sent,
        "applied_at": app.applied_at.isoformat() if app.applied_at else "",
        "response_received_at": app.response_received_at.isoformat() if app.response_received_at else None,
        "notes": app.notes,
        "company_response": app.company_response,
        "job_details": {
            "company_description": job.company_description if job else "",
            "salary": job.salary if job else "",
            "location": job.location if job else "",
            "source_url": job.source_url if job else "",
        },
    }


@router.patch("/{app_id}")
def update_application_status(app_id: int, update: StatusUpdate):
    """Update an application's status."""
    tracker = TrackerAgent()
    success = tracker.update_application_status(app_id, update.status, update.notes or "")
    if success:
        return {"status": "updated"}
    return {"error": "Failed to update"}, 400
