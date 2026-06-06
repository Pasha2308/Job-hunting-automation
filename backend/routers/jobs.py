"""
Jobs router — CRUD for job listings.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlmodel import Session, select, col

from database import get_session
from models import Job, JobStatus

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
def list_jobs(
    status: Optional[str] = Query(None, description="Filter by status"),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    min_score: Optional[int] = Query(None, description="Minimum match score"),
    search: Optional[str] = Query(None, description="Search in title/company"),
    limit: int = Query(100, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    """List jobs with filtering."""
    query = select(Job)

    if status:
        query = query.where(Job.status == status)
    else:
        # By default, exclude skipped jobs
        query = query.where(Job.status != JobStatus.SKIPPED.value)

    if platform:
        query = query.where(Job.source_platform == platform)

    if min_score is not None:
        query = query.where(Job.match_score >= min_score)

    if search:
        query = query.where(
            col(Job.title).contains(search) | col(Job.company).contains(search)
        )

    # Order by match_score descending, then by scraped_at
    query = query.order_by(col(Job.match_score).desc(), col(Job.scraped_at).desc())
    query = query.offset(offset).limit(limit)

    jobs = session.exec(query).all()

    # Get total count
    count_query = select(Job)
    if status:
        count_query = count_query.where(Job.status == status)
    else:
        count_query = count_query.where(Job.status != JobStatus.SKIPPED.value)
    total = len(session.exec(count_query).all())

    return {
        "jobs": [_job_to_dict(j) for j in jobs],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/stats")
def get_job_stats(session: Session = Depends(get_session)):
    """Get job pipeline statistics."""
    all_jobs = session.exec(select(Job)).all()
    stats = {}
    for status in JobStatus:
        stats[status.value] = sum(1 for j in all_jobs if j.status == status.value)
    
    stats["total"] = len(all_jobs)
    stats["avg_score"] = round(
        sum(j.match_score for j in all_jobs if j.match_score) / max(1, sum(1 for j in all_jobs if j.match_score)),
        1,
    )
    return stats


@router.get("/{job_id}")
def get_job(job_id: int, session: Session = Depends(get_session)):
    """Get a single job by ID."""
    job = session.get(Job, job_id)
    if not job:
        return {"error": "Job not found"}, 404
    return _job_to_dict(job)


@router.patch("/{job_id}")
def update_job(job_id: int, update: JobUpdate, session: Session = Depends(get_session)):
    """Update a job's status or notes."""
    job = session.get(Job, job_id)
    if not job:
        return {"error": "Job not found"}, 404

    if update.status:
        job.status = update.status
    
    session.add(job)
    session.commit()
    session.refresh(job)

    return _job_to_dict(job)


@router.post("/select")
def select_jobs(job_ids: List[int], session: Session = Depends(get_session)):
    """Mark multiple jobs as selected for application."""
    updated = 0
    for jid in job_ids:
        job = session.get(Job, jid)
        if job and job.status in (JobStatus.MATCHED.value, JobStatus.NEW.value):
            job.status = JobStatus.SELECTED.value
            session.add(job)
            updated += 1

    session.commit()
    return {"updated": updated}


@router.post("/deselect")
def deselect_jobs(job_ids: List[int], session: Session = Depends(get_session)):
    """Un-select jobs."""
    updated = 0
    for jid in job_ids:
        job = session.get(Job, jid)
        if job and job.status == JobStatus.SELECTED.value:
            job.status = JobStatus.MATCHED.value
            session.add(job)
            updated += 1

    session.commit()
    return {"updated": updated}


def _job_to_dict(job: Job) -> dict:
    """Convert a Job model to a dict for JSON serialization."""
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "company_slug": job.company_slug,
        "company_batch": job.company_batch,
        "company_description": job.company_description,
        "company_logo_url": job.company_logo_url,
        "location": job.location,
        "salary": job.salary,
        "job_type": job.job_type,
        "role_type": job.role_type,
        "source_platform": job.source_platform,
        "source_url": job.source_url,
        "apply_url": job.apply_url,
        "external_id": job.external_id,
        "match_score": job.match_score,
        "match_tier": job.match_tier,
        "match_reasons": job.match_reasons or [],
        "concerns": job.concerns or [],
        "personalized_pitch": job.personalized_pitch,
        "status": job.status,
        "scraped_at": job.scraped_at.isoformat() if job.scraped_at else "",
    }
