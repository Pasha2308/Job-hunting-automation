"""
Pipeline router — Triggers discovery and apply pipelines.
Includes SSE endpoint for real-time status updates.
"""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agents.orchestrator import OrchestratorAgent

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])

# ── In-memory status store for SSE ─────────────────────────────────────
_status_events: List[dict] = []
_status_lock = asyncio.Lock()


async def _add_status_event(agent: str, message: str, data: dict):
    """Add a status event to the store."""
    async with _status_lock:
        _status_events.append({
            "id": len(_status_events),
            "agent": agent,
            "message": message,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })


def _status_callback(agent_name: str, message: str, data: dict):
    """Sync wrapper for status callback."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_add_status_event(agent_name, message, data))
    except RuntimeError:
        # No event loop running, skip
        pass


# ── Request Models ─────────────────────────────────────────────────────

class ApplyRequest(BaseModel):
    job_ids: List[int] = []


# ── Pipeline State ─────────────────────────────────────────────────────
_pipeline_running = False
_pipeline_result = None


# ── Endpoints ──────────────────────────────────────────────────────────

@router.post("/discover")
async def run_discovery(background_tasks: BackgroundTasks):
    """Trigger the discovery pipeline (Scout → Filter)."""
    global _pipeline_running, _pipeline_result, _status_events

    if _pipeline_running:
        return {"status": "busy", "message": "A pipeline is already running"}

    _status_events.clear()
    _pipeline_running = True
    _pipeline_result = None

    async def _run():
        global _pipeline_running, _pipeline_result
        try:
            orchestrator = OrchestratorAgent(status_callback=_status_callback)
            _pipeline_result = await orchestrator.run(pipeline="discover")
        except Exception as e:
            _pipeline_result = {"error": str(e)}
        finally:
            _pipeline_running = False

    background_tasks.add_task(_run)

    return {"status": "started", "message": "Discovery pipeline started"}


@router.post("/apply")
async def run_apply(req: ApplyRequest, background_tasks: BackgroundTasks):
    """Trigger the apply pipeline for selected jobs."""
    global _pipeline_running, _pipeline_result, _status_events

    if _pipeline_running:
        return {"status": "busy", "message": "A pipeline is already running"}

    _status_events.clear()
    _pipeline_running = True
    _pipeline_result = None

    async def _run():
        global _pipeline_running, _pipeline_result
        try:
            orchestrator = OrchestratorAgent(status_callback=_status_callback)
            _pipeline_result = await orchestrator.run(pipeline="apply", job_ids=req.job_ids)
        except Exception as e:
            _pipeline_result = {"error": str(e)}
        finally:
            _pipeline_running = False

    background_tasks.add_task(_run)

    return {"status": "started", "message": "Apply pipeline started"}


@router.get("/status")
async def get_pipeline_status():
    """Get current pipeline status (polling endpoint)."""
    return {
        "running": _pipeline_running,
        "result": _pipeline_result.data if _pipeline_result and hasattr(_pipeline_result, 'data') else _pipeline_result,
        "events_count": len(_status_events),
    }


@router.get("/events")
async def stream_events():
    """SSE endpoint for real-time agent status updates."""
    async def event_generator():
        last_id = 0
        while True:
            # Check for new events
            async with _status_lock:
                new_events = [e for e in _status_events if e["id"] >= last_id]

            for event in new_events:
                data = json.dumps(event)
                yield f"data: {data}\n\n"
                last_id = event["id"] + 1

            # Send pipeline state
            state = {"running": _pipeline_running}
            if not _pipeline_running and _pipeline_result:
                state["complete"] = True
                if hasattr(_pipeline_result, 'data'):
                    state["result"] = _pipeline_result.data
                yield f"data: {json.dumps(state)}\n\n"
                break

            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
