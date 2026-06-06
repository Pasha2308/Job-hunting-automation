"""
FilterAgent — Job Matching & Scoring Agent.
Two-tier filtering: fast keyword pre-filter + LLM deep scoring.
"""
from typing import List, Optional

from sqlmodel import Session, select

from agents.base import BaseAgent, AgentResult, StatusCallback
from config import (
    ROLE_KEYWORDS,
    TARGET_LOCATIONS,
    TARGET_ROLES,
    MATCH_SCORE_THRESHOLD,
    MATCH_STRONG_THRESHOLD,
    RESUME_PATH,
)
from database import get_sync_session
from models import Job, JobStatus, MatchTier, UserProfile


class FilterAgent(BaseAgent):
    """
    Scores and filters scraped jobs against the user's profile.
    
    Tier 1: Fast keyword matching (no LLM, instant)
    Tier 2: Deep LLM scoring with Vertex AI (for tier 1 matches)
    """

    name = "filter"
    description = "Scores and filters jobs against user profile"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        super().__init__(pipeline_run_id, status_callback)

    async def execute(self, **kwargs) -> AgentResult:
        """
        Filter all unscored jobs (status=new) through the two-tier system.
        """
        result = AgentResult()
        session = get_sync_session()

        try:
            # Get all unscored jobs
            new_jobs = session.exec(
                select(Job).where(Job.status == JobStatus.NEW.value)
            ).all()

            if not new_jobs:
                self.log("📭 No new jobs to filter")
                result.success = True
                result.data = {"filtered": 0, "matched": 0, "skipped": 0}
                return result

            self.log(f"🎯 Filtering {len(new_jobs)} new jobs...")

            # Load user profile for LLM scoring
            profile = session.exec(select(UserProfile)).first()
            resume_text = self._load_resume()

            matched = 0
            skipped = 0

            for i, job in enumerate(new_jobs):
                # Tier 1: Fast pre-filter
                if not self._passes_prefilter(job):
                    job.status = JobStatus.SKIPPED.value
                    job.match_score = 0
                    job.match_tier = MatchTier.WEAK.value
                    session.add(job)
                    skipped += 1
                    continue

                # Tier 2: LLM deep scoring
                self.log(f"🧠 [{i+1}/{len(new_jobs)}] Scoring: {job.title} @ {job.company}")
                score_data = await self._llm_score(job, profile, resume_text)

                if score_data:
                    job.match_score = score_data.get("match_score", 50)
                    job.match_reasons = score_data.get("match_reasons", [])
                    job.concerns = score_data.get("concerns", [])
                    job.personalized_pitch = score_data.get("personalized_pitch", "")
                else:
                    # LLM failed, give benefit of the doubt
                    job.match_score = 60

                # Assign tier
                if job.match_score >= MATCH_STRONG_THRESHOLD:
                    job.match_tier = MatchTier.STRONG.value
                elif job.match_score >= MATCH_SCORE_THRESHOLD:
                    job.match_tier = MatchTier.GOOD.value
                else:
                    job.match_tier = MatchTier.WEAK.value

                # Set status based on score
                if job.match_score >= MATCH_SCORE_THRESHOLD:
                    job.status = JobStatus.MATCHED.value
                    matched += 1
                else:
                    job.status = JobStatus.SKIPPED.value
                    skipped += 1

                session.add(job)

                # Commit in batches
                if (i + 1) % 10 == 0:
                    session.commit()

            session.commit()

            self.log(f"🏁 Filter complete: {matched} matched, {skipped} skipped")
            result.success = True
            result.data = {"filtered": len(new_jobs), "matched": matched, "skipped": skipped}

        except Exception as e:
            result.add_error(f"Filter failed: {e}")
            session.rollback()
        finally:
            session.close()

        return result

    # ── Tier 1: Fast Pre-Filter ────────────────────────────────────────

    def _passes_prefilter(self, job: Job) -> bool:
        """
        Fast keyword-based filtering. No LLM calls.
        Returns True if job title or role_type matches target roles.
        """
        title_lower = job.title.lower()
        role_lower = job.role_type.lower() if job.role_type else ""

        # Check if any role keyword appears in the title
        title_match = any(kw in title_lower for kw in ROLE_KEYWORDS)

        # Check if role_type matches (e.g., "Operations", "Product")
        role_match = any(
            kw in role_lower
            for kw in ["product", "operations", "marketing", "sales", "support", "science"]
        )

        # If title directly matches any target role, strong pass
        for target in TARGET_ROLES:
            if target.lower() in title_lower:
                return True

        # Location check (if location data is available)
        if job.location:
            loc_lower = job.location.lower()
            location_match = any(loc.lower() in loc_lower for loc in TARGET_LOCATIONS)
            # "Remote" always matches
            if "remote" in loc_lower or "anywhere" in loc_lower:
                location_match = True
        else:
            location_match = True  # No location data = don't filter on location

        return (title_match or role_match) and location_match

    # ── Tier 2: LLM Deep Scoring ───────────────────────────────────────

    async def _llm_score(self, job: Job, profile: Optional[UserProfile], resume_text: str) -> Optional[dict]:
        """Use Vertex AI to deeply score the job match."""
        bio = profile.bio if profile else "Startup founder and operator. Built TuneWave to ₹1.5 Cr ARR. Built SkillDoze (HR+EdTech). Strong in AI Systems, Infrastructure, and Product."
        grill_answers = ""
        if profile and profile.grill_answers:
            grill_answers = "\n".join(f"- {k}: {v}" for k, v in profile.grill_answers.items())

        target_roles_str = ", ".join(TARGET_ROLES[:15])

        prompt = f"""You are a career matching AI. Evaluate how well this job matches the candidate's profile.

CANDIDATE PROFILE:
- Name: Mohammed Pasha
- Bio: {bio}
- Target Roles: {target_roles_str}
- Location: Hyderabad, India (open to relocate, needs visa sponsorship for US/UK/EU/SG/AU/NZ/CA)
- Key Achievements: Scaled TuneWave to ₹1.5 Cr ARR, contributed to exit before age 22, advises 7+ startups, VC Scout at LvlUp Ventures
- Skills: AI systems, multi-agent orchestration, product ops, startup operations, founder-led growth

RESUME EXCERPT:
{resume_text[:3000]}

{f"ADDITIONAL CONTEXT FROM INTERVIEW:{chr(10)}{grill_answers}" if grill_answers else ""}

JOB DETAILS:
- Title: {job.title}
- Company: {job.company} ({job.company_batch})
- Description: {job.company_description}
- Location: {job.location}
- Salary: {job.salary}
- Type: {job.job_type}
- Role Category: {job.role_type}

SCORING CRITERIA:
- 85-100: Perfect match — title directly matches target roles, location works, experience aligns
- 70-84: Strong match — related role, transferable skills, location acceptable
- 55-69: Possible match — somewhat related, might require stretch
- 0-54: Poor match — wrong domain, wrong seniority, or completely unrelated

Return a JSON object with:
{{
    "match_score": <int 0-100>,
    "match_reasons": ["reason1", "reason2", "reason3"],
    "concerns": ["concern1", "concern2"],
    "personalized_pitch": "A 2-3 sentence pitch explaining why Pasha is a great fit for THIS specific role at THIS specific company. Reference specific achievements."
}}"""

        return await self.llm_call(prompt, response_format="json", temperature=0.3)

    # ── Resume Loading ─────────────────────────────────────────────────

    def _load_resume(self) -> str:
        """Load resume text from file."""
        try:
            if RESUME_PATH.exists():
                return RESUME_PATH.read_text(encoding="utf-8")
        except Exception:
            pass
        return ""
