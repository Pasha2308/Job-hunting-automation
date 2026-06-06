"""
ProfileAgent — User Profile & Grill-Me Interview Agent.
Manages the interactive Q&A to build a comprehensive user profile.
"""
from typing import Dict, List, Any, Optional

from sqlmodel import Session, select

from agents.base import BaseAgent, AgentResult, StatusCallback
from config import (
    USER_NAME, USER_EMAIL, USER_PHONE, USER_LOCATION,
    USER_LINKEDIN, USER_GITHUB, USER_PORTFOLIO,
    TARGET_ROLES, TARGET_LOCATIONS, RESUME_PATH,
)
from database import get_sync_session
from models import UserProfile


# ── Grill-Me Question Bank ────────────────────────────────────────────

GRILL_CATEGORIES = {
    "identity": {
        "label": "👤 Identity & Contact",
        "questions": [
            ("full_name", "What is your full legal name?"),
            ("preferred_name", "What name do you prefer to go by?"),
            ("email", "What is your primary email for job applications?"),
            ("phone", "What is your phone number (with country code)?"),
            ("current_location", "Where are you currently based?"),
            ("linkedin", "What is your LinkedIn profile URL?"),
            ("github", "What is your GitHub profile URL?"),
            ("portfolio", "Do you have a personal website or portfolio? URL?"),
        ],
    },
    "experience": {
        "label": "💼 Work Experience",
        "questions": [
            ("career_summary", "Give me a 3-4 sentence summary of your career journey so far."),
            ("biggest_achievement", "What is your single biggest professional achievement? Include numbers if possible."),
            ("leadership_example", "Describe a time you led a team or project. What was the outcome?"),
            ("failure_lesson", "Tell me about a professional failure and what you learned from it."),
            ("technical_depth", "What's the most technically complex thing you've built or worked on?"),
        ],
    },
    "startups": {
        "label": "🚀 Startup Experience",
        "questions": [
            ("startup_experience", "Have you founded or worked at startups? Describe your roles and the companies."),
            ("zero_to_one", "Have you built something from 0 to 1? What was it and how far did you take it?"),
            ("metrics", "What key metrics have you driven? (ARR, users, revenue, etc.)"),
            ("exit_experience", "Have you been part of a startup exit, acquisition, or fundraise? Describe it."),
            ("advisor_experience", "Have you advised or mentored other startups? In what capacity?"),
        ],
    },
    "motivation": {
        "label": "🔥 Motivation & Values",
        "questions": [
            ("why_startups", "Why do you want to work at a startup instead of a big company?"),
            ("what_excites", "What excites you most about early-stage companies?"),
            ("ideal_company", "Describe your ideal company to work for — stage, size, industry, culture."),
            ("impact_desire", "What kind of impact do you want to have in your next role?"),
            ("deal_breakers", "What are your deal-breakers in a job? (Things that would make you say no)"),
        ],
    },
    "skills": {
        "label": "🛠️ Skills & Strengths",
        "questions": [
            ("top_skills", "What are your top 5 professional skills?"),
            ("ai_skills", "Describe your experience with AI/ML systems, if any."),
            ("tools_stack", "What tools, platforms, and tech stack are you most proficient with?"),
            ("superpower", "What is your professional superpower — the thing you do better than most people?"),
            ("growth_areas", "What skills are you actively trying to develop?"),
        ],
    },
    "availability": {
        "label": "📅 Availability & Logistics",
        "questions": [
            ("start_date", "When can you start a new role?"),
            ("relocation", "Are you open to relocating? If yes, where?"),
            ("visa_status", "Do you need visa sponsorship? For which countries?"),
            ("work_preference", "Do you prefer remote, hybrid, or on-site work?"),
            ("time_zone", "What time zone do you work in?"),
        ],
    },
    "compensation": {
        "label": "💰 Compensation",
        "questions": [
            ("salary_expectation", "What are your salary expectations? (Range is fine)"),
            ("equity_interest", "Are you open to equity-heavy compensation at early-stage startups?"),
            ("minimum_salary", "What is the minimum salary you'd consider?"),
        ],
    },
    "edge_cases": {
        "label": "⚡ The Hard Questions",
        "questions": [
            ("why_hire_you", "Why should a founder hire you over 100 other applicants?"),
            ("unique_perspective", "What unique perspective or experience do you bring that most candidates don't?"),
            ("controversial_opinion", "What's a contrarian or unconventional belief you hold about startups or business?"),
            ("founder_message", "If you could send one message to a YC founder about why they should meet you, what would it say?"),
        ],
    },
}


class ProfileAgent(BaseAgent):
    """
    Manages user profile through the Grill-Me interview process.
    
    The profile data is used by:
    - FilterAgent (to score job matches)
    - ApplyAgent (to generate personalized application messages)
    """

    name = "profile"
    description = "Manages user profile and grill-me interview"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        super().__init__(pipeline_run_id, status_callback)

    async def execute(self, **kwargs) -> AgentResult:
        """
        Initialize or return the current profile status.
        """
        result = AgentResult()
        profile = self.get_or_create_profile()

        # Calculate completion
        total_questions = sum(len(cat["questions"]) for cat in GRILL_CATEGORIES.values())
        answered = len(profile.grill_answers)
        completion = round((answered / total_questions) * 100) if total_questions > 0 else 0

        result.success = True
        result.data = {
            "profile_id": profile.id,
            "name": profile.name,
            "completion_pct": completion,
            "answered": answered,
            "total_questions": total_questions,
        }
        return result

    # ── Profile CRUD ───────────────────────────────────────────────────

    def get_or_create_profile(self) -> UserProfile:
        """Get existing profile or create default from config."""
        session = get_sync_session()
        try:
            profile = session.exec(select(UserProfile)).first()
            if not profile:
                resume_text = ""
                try:
                    if RESUME_PATH.exists():
                        resume_text = RESUME_PATH.read_text(encoding="utf-8")
                except Exception:
                    pass

                profile = UserProfile(
                    name=USER_NAME,
                    email=USER_EMAIL,
                    phone=USER_PHONE,
                    location=USER_LOCATION,
                    linkedin_url=USER_LINKEDIN,
                    github_url=USER_GITHUB,
                    portfolio_url=USER_PORTFOLIO,
                    bio="Startup operator, founder, and advisor. Scaled TuneWave to ₹1.5 Cr ARR, contributed to exit before age 22. Advises 7+ startups. VC Scout at LvlUp Ventures.",
                    resume_text=resume_text,
                    target_roles=TARGET_ROLES,
                    target_locations=TARGET_LOCATIONS,
                    open_to_relocate=True,
                    grill_answers={},
                )
                session.add(profile)
                session.commit()
                session.refresh(profile)
            return profile
        finally:
            session.close()

    def get_next_questions(self) -> Dict[str, Any]:
        """
        Get the next unanswered category of questions.
        Returns the category info and list of unanswered questions.
        """
        session = get_sync_session()
        try:
            profile = session.exec(select(UserProfile)).first()
            answered_keys = set(profile.grill_answers.keys()) if profile and profile.grill_answers else set()

            for cat_key, cat_data in GRILL_CATEGORIES.items():
                unanswered = []
                for q_key, q_text in cat_data["questions"]:
                    full_key = f"{cat_key}.{q_key}"
                    if full_key not in answered_keys:
                        unanswered.append({"key": full_key, "question": q_text})

                if unanswered:
                    return {
                        "category": cat_key,
                        "label": cat_data["label"],
                        "questions": unanswered,
                        "is_complete": False,
                    }

            return {"category": None, "label": "✅ All Done!", "questions": [], "is_complete": True}
        finally:
            session.close()

    def save_answers(self, answers: Dict[str, str]) -> bool:
        """
        Save grill-me answers to the profile.
        answers: {"category.question_key": "answer_text"}
        """
        session = get_sync_session()
        try:
            profile = session.exec(select(UserProfile)).first()
            if not profile:
                return False

            current = dict(profile.grill_answers) if profile.grill_answers else {}
            current.update(answers)
            profile.grill_answers = current

            from datetime import datetime, timezone
            profile.updated_at = datetime.now(timezone.utc)

            session.add(profile)
            session.commit()
            return True
        except Exception:
            session.rollback()
            return False
        finally:
            session.close()

    def get_all_categories(self) -> List[Dict[str, Any]]:
        """Return all categories with their completion status."""
        session = get_sync_session()
        try:
            profile = session.exec(select(UserProfile)).first()
            answered_keys = set(profile.grill_answers.keys()) if profile and profile.grill_answers else set()

            categories = []
            for cat_key, cat_data in GRILL_CATEGORIES.items():
                total = len(cat_data["questions"])
                done = sum(
                    1 for q_key, _ in cat_data["questions"]
                    if f"{cat_key}.{q_key}" in answered_keys
                )
                categories.append({
                    "key": cat_key,
                    "label": cat_data["label"],
                    "total": total,
                    "done": done,
                    "complete": done == total,
                })
            return categories
        finally:
            session.close()
