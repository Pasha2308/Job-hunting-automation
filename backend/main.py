"""
JobPilot API — Multi-Agent Job Hunt System.
"""
import sys
import os
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# Fix Unicode output on Windows
sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import init_db
from routers import pipeline, jobs, profile, applications

app = FastAPI(
    title="JobPilot API",
    description="Multi-Agent Job Hunt Automation System",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()
    print("🚀 JobPilot API started — Multi-Agent System ready")


# ── Routers ────────────────────────────────────────────────────────────
app.include_router(pipeline.router)
app.include_router(jobs.router)
app.include_router(profile.router)
app.include_router(applications.router)


@app.get("/")
def read_root():
    return {
        "name": "JobPilot API",
        "version": "2.0.0",
        "agents": ["scout", "filter", "profile", "apply", "tracker", "orchestrator"],
        "platforms": ["yc"],
        "status": "ready",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
