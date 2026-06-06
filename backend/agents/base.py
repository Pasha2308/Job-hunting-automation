"""
Base agent class and result types for the multi-agent system.
All agents inherit from BaseAgent and return AgentResult.
"""
import asyncio
import json
import traceback
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from google import genai
from google.genai import types
from sqlmodel import Session

from config import (
    GOOGLE_CLOUD_PROJECT,
    GOOGLE_CLOUD_LOCATION,
    GEMINI_MODEL,
    LLM_RETRY_ATTEMPTS,
    LLM_TIMEOUT_SECONDS,
)
from database import get_sync_session
from models import AgentRun, AgentStatus


# ── Agent Result ───────────────────────────────────────────────────────

@dataclass
class AgentResult:
    """Standard result returned by all agents."""
    success: bool = False
    data: Any = None
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def add_error(self, msg: str):
        self.errors.append(msg)
        self.success = False

    def add_warning(self, msg: str):
        self.warnings.append(msg)


# ── Status Callback ────────────────────────────────────────────────────

StatusCallback = Optional[Callable[[str, str, dict], None]]
"""Signature: callback(agent_name, message, extra_data)"""


# ── Base Agent ─────────────────────────────────────────────────────────

class BaseAgent(ABC):
    """
    Abstract base class for all agents in the system.
    
    Provides:
    - Structured logging to the AgentRun DB table
    - Vertex AI / Gemini LLM wrapper with retries
    - Status broadcasting (for SSE to frontend)
    - Error analysis and adaptive handling
    """

    name: str = "base"
    description: str = "Base agent"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        self.pipeline_run_id = pipeline_run_id or str(uuid.uuid4())[:8]
        self.status_callback = status_callback
        self._client: Optional[genai.Client] = None
        self._run_id: Optional[int] = None

    # ── LLM Client ─────────────────────────────────────────────────────

    @property
    def llm_client(self) -> Optional[genai.Client]:
        """Lazy-init Vertex AI / Gemini client."""
        if self._client is None:
            try:
                self._client = genai.Client(
                    vertexai=True,
                    project=GOOGLE_CLOUD_PROJECT,
                    location=GOOGLE_CLOUD_LOCATION,
                )
            except Exception as e:
                self.log(f"⚠️ Failed to init Vertex AI client: {e}")
                self._client = None
        return self._client

    # ── LLM Call ───────────────────────────────────────────────────────

    async def llm_call(
        self,
        prompt: str,
        response_format: str = "text",  # "text" or "json"
        model: str = None,
        temperature: float = 0.7,
    ) -> Optional[Any]:
        """
        Call Gemini with retry logic and error handling.
        
        Args:
            prompt: The prompt to send
            response_format: "text" for raw text, "json" for parsed JSON
            model: Override the default model
            temperature: Generation temperature
            
        Returns:
            str (text mode) or dict/list (json mode) or None on failure
        """
        client = self.llm_client
        if not client:
            self.log("⚠️ No LLM client available")
            return None

        model_name = model or GEMINI_MODEL
        config_kwargs = {"temperature": temperature}
        if response_format == "json":
            config_kwargs["response_mime_type"] = "application/json"

        for attempt in range(LLM_RETRY_ATTEMPTS + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                
                text = response.text.strip()
                
                if response_format == "json":
                    # Clean potential markdown code blocks
                    if text.startswith("```"):
                        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
                        if text.endswith("```"):
                            text = text[:-3]
                        text = text.strip()
                    return json.loads(text)
                
                return text

            except json.JSONDecodeError as e:
                self.log(f"⚠️ JSON parse error (attempt {attempt+1}): {e}")
                if attempt < LLM_RETRY_ATTEMPTS:
                    await asyncio.sleep(1)
            except Exception as e:
                self.log(f"⚠️ LLM call error (attempt {attempt+1}): {e}")
                if attempt < LLM_RETRY_ATTEMPTS:
                    await asyncio.sleep(2)

        return None

    # ── Logging ────────────────────────────────────────────────────────

    def log(self, message: str, data: dict = None):
        """Log a message and broadcast to status callback."""
        timestamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        print(f"[{timestamp}] [{self.name}] {message}")
        
        if self.status_callback:
            try:
                self.status_callback(self.name, message, data or {})
            except Exception:
                pass

    # ── DB Run Tracking ────────────────────────────────────────────────

    def _start_run(self) -> int:
        """Record the start of an agent run in the DB."""
        session = get_sync_session()
        try:
            run = AgentRun(
                agent_name=self.name,
                pipeline_run_id=self.pipeline_run_id,
                status=AgentStatus.RUNNING.value,
            )
            session.add(run)
            session.commit()
            session.refresh(run)
            self._run_id = run.id
            return run.id
        finally:
            session.close()

    def _complete_run(self, result: AgentResult):
        """Record the completion of an agent run."""
        if not self._run_id:
            return
        session = get_sync_session()
        try:
            run = session.get(AgentRun, self._run_id)
            if run:
                run.status = AgentStatus.COMPLETED.value if result.success else AgentStatus.FAILED.value
                run.completed_at = datetime.now(timezone.utc)
                run.result_summary = {
                    "success": result.success,
                    "errors": result.errors,
                    "warnings": result.warnings,
                    **result.metadata,
                }
                run.error_log = "\n".join(result.errors) if result.errors else ""
                session.add(run)
                session.commit()
        finally:
            session.close()

    # ── Execution Wrapper ──────────────────────────────────────────────

    async def run(self, **kwargs) -> AgentResult:
        """
        Main entry point. Wraps execute() with logging and error handling.
        """
        self.log(f"🚀 Starting {self.name}...")
        self._start_run()

        try:
            result = await self.execute(**kwargs)
            if result.success:
                self.log(f"✅ {self.name} completed successfully")
            else:
                self.log(f"❌ {self.name} completed with errors: {result.errors}")
        except Exception as e:
            tb = traceback.format_exc()
            self.log(f"💥 {self.name} crashed: {e}")
            result = AgentResult(
                success=False,
                errors=[str(e), tb],
            )

        self._complete_run(result)
        return result

    # ── Abstract Execute ───────────────────────────────────────────────

    @abstractmethod
    async def execute(self, **kwargs) -> AgentResult:
        """Override this in each agent. Contains the actual logic."""
        raise NotImplementedError
