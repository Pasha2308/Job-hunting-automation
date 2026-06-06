"""
Profile router — User profile CRUD and Grill-Me interview endpoints.
"""
from typing import Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from agents.profile import ProfileAgent
from database import get_session
from models import UserProfile

router = APIRouter(prefix="/api/profile", tags=["profile"])

_profile_agent = ProfileAgent()


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    bio: Optional[str] = None


class GrillAnswers(BaseModel):
    answers: Dict[str, str]  # {"category.question_key": "answer"}


@router.get("")
def get_profile(session: Session = Depends(get_session)):
    """Get the current user profile."""
    profile = _profile_agent.get_or_create_profile()
    return _profile_to_dict(profile)


@router.put("")
def update_profile(update: ProfileUpdate, session: Session = Depends(get_session)):
    """Update profile fields."""
    profile = session.exec(select(UserProfile)).first()
    if not profile:
        return {"error": "No profile found"}, 404

    for field, value in update.dict(exclude_none=True).items():
        setattr(profile, field, value)

    from datetime import datetime, timezone
    profile.updated_at = datetime.now(timezone.utc)

    session.add(profile)
    session.commit()
    session.refresh(profile)

    return _profile_to_dict(profile)


@router.get("/grill")
def get_grill_questions():
    """Get the next batch of unanswered grill-me questions."""
    return _profile_agent.get_next_questions()


@router.post("/grill")
def submit_grill_answers(data: GrillAnswers):
    """Submit answers to grill-me questions."""
    success = _profile_agent.save_answers(data.answers)
    if success:
        return {"status": "saved", "next": _profile_agent.get_next_questions()}
    return {"status": "error", "message": "Failed to save answers"}


@router.get("/grill/categories")
def get_grill_categories():
    """Get all grill-me categories with completion status."""
    return _profile_agent.get_all_categories()


@router.get("/grill/all-answers")
def get_all_grill_answers(session: Session = Depends(get_session)):
    """Get all saved grill-me answers."""
    profile = session.exec(select(UserProfile)).first()
    if profile and profile.grill_answers:
        return {"answers": profile.grill_answers}
    return {"answers": {}}


def _profile_to_dict(profile: UserProfile) -> dict:
    return {
        "id": profile.id,
        "name": profile.name,
        "email": profile.email,
        "phone": profile.phone,
        "location": profile.location,
        "linkedin_url": profile.linkedin_url,
        "github_url": profile.github_url,
        "portfolio_url": profile.portfolio_url,
        "bio": profile.bio,
        "target_roles": profile.target_roles or [],
        "target_locations": profile.target_locations or [],
        "open_to_relocate": profile.open_to_relocate,
        "grill_completion": _get_completion(profile),
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else "",
    }


def _get_completion(profile: UserProfile) -> dict:
    from agents.profile import GRILL_CATEGORIES
    total = sum(len(cat["questions"]) for cat in GRILL_CATEGORIES.values())
    answered = len(profile.grill_answers) if profile.grill_answers else 0
    return {
        "answered": answered,
        "total": total,
        "pct": round((answered / total) * 100) if total > 0 else 0,
    }
