"""
ScoutAgent — Job Discovery Agent.
Fetches job listings from configured platforms (currently YC).
"""
from typing import List, Dict, Any

from sqlmodel import Session, select

from agents.base import BaseAgent, AgentResult, StatusCallback
from database import get_sync_session
from models import Job
from platforms.yc import YCPlatform


class ScoutAgent(BaseAgent):
    """
    Discovers job listings from accelerator platforms.
    
    Phase 1: YC only (via Algolia API + scrape fallback)
    Future: Techstars, Antler, EF, etc.
    """

    name = "scout"
    description = "Discovers job listings from accelerator platforms"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        super().__init__(pipeline_run_id, status_callback)
        self.platforms = [YCPlatform()]

    async def execute(self, **kwargs) -> AgentResult:
        """
        Fetch jobs from all configured platforms and save to DB.
        """
        result = AgentResult()
        all_jobs: List[Dict[str, Any]] = []
        total_new = 0
        total_duplicate = 0

        for platform in self.platforms:
            self.log(f"🔍 Scouting {platform.name}...")

            try:
                raw_jobs = await platform.fetch_jobs()
                self.log(f"📦 Found {len(raw_jobs)} raw listings from {platform.name}")
                
                # Save to DB, skip duplicates
                new_count, dup_count = self._save_jobs(raw_jobs, platform.name)
                total_new += new_count
                total_duplicate += dup_count

                self.log(f"💾 Saved {new_count} new jobs, skipped {dup_count} duplicates")
                all_jobs.extend(raw_jobs)

            except Exception as e:
                msg = f"Failed to scout {platform.name}: {e}"
                self.log(f"❌ {msg}")
                result.add_warning(msg)

        result.success = True
        result.data = {"total_fetched": len(all_jobs), "new_saved": total_new, "duplicates": total_duplicate}
        result.metadata = {"platforms_searched": [p.name for p in self.platforms]}

        self.log(f"🏁 Scout complete: {total_new} new jobs from {len(self.platforms)} platform(s)")
        return result

    def _save_jobs(self, raw_jobs: List[Dict[str, Any]], platform_name: str) -> tuple:
        """Save raw jobs to DB, returns (new_count, duplicate_count)."""
        session = get_sync_session()
        new_count = 0
        dup_count = 0

        try:
            for raw in raw_jobs:
                # Check for duplicate by external_id or source_url+title
                ext_id = raw.get("external_id", "")
                source_url = raw.get("source_url", "")
                title = raw.get("title", "")

                existing = None
                if ext_id:
                    existing = session.exec(
                        select(Job).where(
                            Job.external_id == ext_id,
                            Job.source_platform == platform_name,
                        )
                    ).first()

                if not existing and source_url:
                    existing = session.exec(
                        select(Job).where(
                            Job.source_url == source_url,
                            Job.title == title,
                        )
                    ).first()

                if existing:
                    # Update last_seen_at
                    from datetime import datetime, timezone
                    existing.last_seen_at = datetime.now(timezone.utc)
                    session.add(existing)
                    dup_count += 1
                    continue

                # Create new job
                job = Job(
                    title=raw.get("title", ""),
                    company=raw.get("company", ""),
                    company_slug=raw.get("company_slug", ""),
                    company_batch=raw.get("company_batch", ""),
                    company_description=raw.get("company_description", ""),
                    company_logo_url=raw.get("company_logo_url", ""),
                    location=raw.get("location", ""),
                    salary=raw.get("salary", ""),
                    job_type=raw.get("job_type", ""),
                    role_type=raw.get("role_type", ""),
                    source_platform=platform_name,
                    source_url=raw.get("source_url", ""),
                    apply_url=raw.get("apply_url", ""),
                    external_id=ext_id,
                    status="new",
                )
                session.add(job)
                new_count += 1

            session.commit()
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()

        return new_count, dup_count
