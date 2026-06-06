"""
TrackerAgent — Application Tracking Agent.
Monitors and reports on application statuses.
"""
from typing import List, Dict, Any

from sqlmodel import Session, select

from agents.base import BaseAgent, AgentResult, StatusCallback
from database import get_sync_session
from models import Job, Application, JobStatus


class TrackerAgent(BaseAgent):
    """
    Tracks application statuses and generates reports.
    
    Phase 1: Read from DB, generate summary statistics.
    Phase 2 (future): Email integration for auto-detection of responses.
    """

    name = "tracker"
    description = "Tracks application statuses and generates reports"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        super().__init__(pipeline_run_id, status_callback)

    async def execute(self, **kwargs) -> AgentResult:
        """Generate a status report of all applications."""
        result = AgentResult()
        session = get_sync_session()

        try:
            applications = session.exec(select(Application)).all()
            jobs = session.exec(select(Job)).all()

            # Build stats
            job_stats = {}
            for status in JobStatus:
                count = sum(1 for j in jobs if j.status == status.value)
                if count > 0:
                    job_stats[status.value] = count

            app_stats = {
                "total_applications": len(applications),
                "applied": sum(1 for a in applications if a.status == JobStatus.APPLIED.value),
                "responded": sum(1 for a in applications if a.status == JobStatus.RESPONDED.value),
                "interviewing": sum(1 for a in applications if a.status == JobStatus.INTERVIEWING.value),
                "offered": sum(1 for a in applications if a.status == JobStatus.OFFERED.value),
                "rejected": sum(1 for a in applications if a.status == JobStatus.REJECTED.value),
            }

            # Recent applications
            recent = sorted(applications, key=lambda a: a.applied_at, reverse=True)[:10]
            recent_list = []
            for app in recent:
                job = session.get(Job, app.job_id)
                if job:
                    recent_list.append({
                        "id": app.id,
                        "job_id": job.id,
                        "company": job.company,
                        "role": job.title,
                        "status": app.status,
                        "applied_at": app.applied_at.isoformat() if app.applied_at else "",
                        "message_preview": app.message_sent[:100] if app.message_sent else "",
                    })

            result.success = True
            result.data = {
                "job_pipeline": job_stats,
                "application_stats": app_stats,
                "recent_applications": recent_list,
                "total_jobs_in_db": len(jobs),
            }

            self.log(f"📊 Tracker report: {len(applications)} applications, {len(jobs)} total jobs")

        except Exception as e:
            result.add_error(f"Tracker failed: {e}")
        finally:
            session.close()

        return result

    def update_application_status(self, app_id: int, new_status: str, notes: str = "") -> bool:
        """Update the status of an application."""
        session = get_sync_session()
        try:
            app = session.get(Application, app_id)
            if not app:
                return False

            app.status = new_status
            if notes:
                app.notes = notes

            if new_status == JobStatus.RESPONDED.value:
                from datetime import datetime, timezone
                app.response_received_at = datetime.now(timezone.utc)

            # Also update the job status
            job = session.get(Job, app.job_id)
            if job:
                job.status = new_status
                session.add(job)

            session.add(app)
            session.commit()
            return True
        except Exception:
            session.rollback()
            return False
        finally:
            session.close()
