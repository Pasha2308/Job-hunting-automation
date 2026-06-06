"""
OrchestratorAgent — Pipeline Controller.
Coordinates all agents and manages the end-to-end workflow.
"""
import asyncio
import uuid
from typing import Any, Callable, Dict, List, Optional

from agents.base import BaseAgent, AgentResult, StatusCallback
from agents.scout import ScoutAgent
from agents.filter import FilterAgent
from agents.profile import ProfileAgent
from agents.apply import ApplyAgent
from agents.tracker import TrackerAgent


class OrchestratorAgent(BaseAgent):
    """
    The brain of the multi-agent system.
    
    Pipelines:
    1. DISCOVER: ScoutAgent → FilterAgent → Dashboard
    2. APPLY: ApplyAgent → TrackerAgent
    3. STATUS: TrackerAgent report
    """

    name = "orchestrator"
    description = "Coordinates all agents and manages pipelines"

    def __init__(self, status_callback: StatusCallback = None):
        pipeline_id = str(uuid.uuid4())[:8]
        super().__init__(pipeline_id, status_callback)

    async def execute(self, **kwargs) -> AgentResult:
        """Generic execute — routes to specific pipeline."""
        pipeline = kwargs.get("pipeline", "discover")
        
        if pipeline == "discover":
            return await self.run_discovery()
        elif pipeline == "apply":
            job_ids = kwargs.get("job_ids", [])
            return await self.run_apply(job_ids)
        elif pipeline == "status":
            return await self.run_status()
        else:
            return AgentResult(success=False, errors=[f"Unknown pipeline: {pipeline}"])

    # ── Discovery Pipeline ─────────────────────────────────────────────

    async def run_discovery(self) -> AgentResult:
        """
        Full discovery pipeline:
        1. ScoutAgent fetches jobs
        2. FilterAgent scores and filters
        """
        result = AgentResult()

        self.log("🔄 Starting Discovery Pipeline...")

        # Step 1: Scout
        self.log("━" * 40)
        self.log("📡 Phase 1: Scouting job listings...")
        scout = ScoutAgent(
            pipeline_run_id=self.pipeline_run_id,
            status_callback=self.status_callback,
        )
        scout_result = await scout.run()

        if not scout_result.success:
            self.log("❌ Scout phase failed")
            result.add_error("Scout failed")
            result.data = {"scout": scout_result.data}
            return result

        # Step 2: Filter
        self.log("━" * 40)
        self.log("🎯 Phase 2: Filtering and scoring jobs...")
        filter_agent = FilterAgent(
            pipeline_run_id=self.pipeline_run_id,
            status_callback=self.status_callback,
        )
        filter_result = await filter_agent.run()

        if not filter_result.success:
            self.log("⚠️ Filter phase had errors, but scout data is saved")
            result.add_warning("Filter had issues")

        # Combine results
        result.success = True
        result.data = {
            "scout": scout_result.data,
            "filter": filter_result.data,
        }

        self.log("━" * 40)
        self.log("🏁 Discovery Pipeline complete!")
        self.log(f"  📦 Fetched: {scout_result.data.get('total_fetched', 0)} jobs")
        self.log(f"  ✅ Matched: {filter_result.data.get('matched', 0)} jobs")
        self.log(f"  ⏭️ Skipped: {filter_result.data.get('skipped', 0)} jobs")

        return result

    # ── Apply Pipeline ─────────────────────────────────────────────────

    async def run_apply(self, job_ids: List[int] = None) -> AgentResult:
        """
        Apply pipeline:
        1. ApplyAgent submits applications
        2. TrackerAgent records results
        """
        result = AgentResult()

        self.log("🔄 Starting Apply Pipeline...")

        # Step 1: Apply
        apply_agent = ApplyAgent(
            pipeline_run_id=self.pipeline_run_id,
            status_callback=self.status_callback,
        )
        apply_result = await apply_agent.run(job_ids=job_ids or [])

        if not apply_result.success:
            self.log("❌ Apply phase failed")
            result.add_error("Apply failed")
            result.data = {"apply": apply_result.data}
            return result

        # Step 2: Tracker report
        tracker = TrackerAgent(
            pipeline_run_id=self.pipeline_run_id,
            status_callback=self.status_callback,
        )
        tracker_result = await tracker.run()

        result.success = True
        result.data = {
            "apply": apply_result.data,
            "tracker": tracker_result.data,
        }

        self.log("🏁 Apply Pipeline complete!")
        return result

    # ── Status Pipeline ────────────────────────────────────────────────

    async def run_status(self) -> AgentResult:
        """Get current status report."""
        tracker = TrackerAgent(
            pipeline_run_id=self.pipeline_run_id,
            status_callback=self.status_callback,
        )
        return await tracker.run()
