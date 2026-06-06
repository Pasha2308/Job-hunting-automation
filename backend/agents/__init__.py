"""
Agents package for the Job Hunt Multi-Agent System.
"""
from agents.base import BaseAgent, AgentResult
from agents.scout import ScoutAgent
from agents.filter import FilterAgent
from agents.profile import ProfileAgent
from agents.apply import ApplyAgent
from agents.tracker import TrackerAgent
from agents.orchestrator import OrchestratorAgent

__all__ = [
    "BaseAgent",
    "AgentResult",
    "ScoutAgent",
    "FilterAgent",
    "ProfileAgent",
    "ApplyAgent",
    "TrackerAgent",
    "OrchestratorAgent",
]
