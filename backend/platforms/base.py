"""
Base platform interface. Each accelerator/job board implements this.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BasePlatform(ABC):
    """
    Interface for job platforms (YC, Techstars, Antler, etc.).
    Each platform knows how to:
    1. Fetch job listings
    2. Apply to a specific job
    """

    name: str = "base"
    base_url: str = ""

    @abstractmethod
    async def fetch_jobs(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Fetch raw job listings from the platform.
        Returns a list of dicts with standardized keys:
        {
            "title", "company", "company_slug", "company_batch",
            "company_description", "company_logo_url",
            "location", "salary", "job_type", "role_type",
            "source_url", "apply_url", "external_id"
        }
        """
        raise NotImplementedError

    @abstractmethod
    async def get_apply_instructions(self) -> Dict[str, Any]:
        """
        Returns platform-specific application instructions for the ApplyAgent.
        {
            "method": "browser_chat" | "form" | "email",
            "steps": [...],
            "selectors": {...},
            "constraints": {...}
        }
        """
        raise NotImplementedError
