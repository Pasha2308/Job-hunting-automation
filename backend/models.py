"""
Data models for the Job Hunt Multi-Agent System.
"""
from sqlmodel import SQLModel, Field, Column, JSON, Relationship
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from enum import Enum


# ── Enums ──────────────────────────────────────────────────────────────

class JobStatus(str, Enum):
    NEW = "new"                    # Just scraped
    MATCHED = "matched"            # Passed filter, shown on dashboard
    SKIPPED = "skipped"            # Below threshold or manually dismissed
    SELECTED = "selected"          # User selected for application
    APPLYING = "applying"          # Agent is currently applying
    APPLIED = "applied"            # Application submitted
    RESPONDED = "responded"        # Company responded
    INTERVIEWING = "interviewing"  # Interview stage
    OFFERED = "offered"            # Received offer
    REJECTED = "rejected"          # Rejected
    CLOSED = "closed"              # Position closed


class AgentStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class MatchTier(str, Enum):
    STRONG = "strong"      # 75+
    GOOD = "good"          # 55-74
    WEAK = "weak"          # Below 55


# ── User Profile ───────────────────────────────────────────────────────

class UserProfile(SQLModel, table=True):
    __tablename__ = "user_profile"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    bio: str = ""
    resume_text: str = ""
    resume_pdf_path: Optional[str] = None

    # Target preferences
    target_roles: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    target_locations: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    open_to_relocate: bool = True

    # Grill-me interview answers: {"category.question_key": "answer"}
    grill_answers: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ── Job Listing ────────────────────────────────────────────────────────

class Job(SQLModel, table=True):
    __tablename__ = "job"

    id: Optional[int] = Field(default=None, primary_key=True)
    
    # Core job data
    title: str
    company: str
    company_slug: str = ""
    company_batch: str = ""            # e.g., "W21", "S20"
    company_description: str = ""
    company_logo_url: str = ""
    location: str = ""
    salary: str = ""
    job_type: str = ""                 # Fulltime, Part-time, Internship
    role_type: str = ""                # Engineering, Product, Operations, etc.
    
    # Source
    source_platform: str = "yc"        # yc, techstars, antler, etc.
    source_url: str = ""               # Job detail page URL
    apply_url: str = ""                # Direct apply URL
    external_id: Optional[str] = None  # Platform-specific job ID
    
    # Match data (filled by FilterAgent)
    match_score: Optional[int] = None
    match_tier: Optional[str] = None   # "strong", "good", "weak"
    match_reasons: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    concerns: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    personalized_pitch: str = ""       # Pre-generated pitch for apply agent
    
    # Status
    status: str = Field(default=JobStatus.NEW.value)
    
    # Timestamps
    scraped_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ── Application ────────────────────────────────────────────────────────

class Application(SQLModel, table=True):
    __tablename__ = "application"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id")
    
    # What was sent
    message_sent: str = ""             # The actual message submitted
    
    # Status tracking
    status: str = Field(default=JobStatus.APPLIED.value)
    
    # Timestamps
    applied_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    response_received_at: Optional[datetime] = None
    
    # Notes
    notes: str = ""
    company_response: str = ""


# ── Agent Run Log ──────────────────────────────────────────────────────

class AgentRun(SQLModel, table=True):
    __tablename__ = "agent_run"

    id: Optional[int] = Field(default=None, primary_key=True)
    agent_name: str                    # "scout", "filter", "apply", etc.
    pipeline_run_id: str = ""          # Groups agents in one pipeline execution
    
    status: str = Field(default=AgentStatus.RUNNING.value)
    
    # Results
    result_summary: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    error_log: str = ""
    
    # Timing
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
