"""
Y Combinator platform implementation.
Fetches jobs from workatastartup.com via Algolia and direct scraping fallback.
"""
import asyncio
import json
import re
from typing import Any, Dict, List, Optional

import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from config import (
    YC_ALGOLIA_APP_ID,
    YC_JOBS_BASE_URL,
    YC_WAAS_BASE_URL,
    YC_ROLE_SLUGS,
    MAX_JOBS_PER_SCRAPE,
)
from platforms.base import BasePlatform


class YCPlatform(BasePlatform):
    """
    Y Combinator / Work at a Startup platform.
    
    Primary: Algolia API (fast, structured)
    Fallback: Scrape ycombinator.com/jobs pages (resilient)
    """

    name = "yc"
    base_url = YC_WAAS_BASE_URL

    def __init__(self):
        self._algolia_key: Optional[str] = None

    # ── Public API ─────────────────────────────────────────────────────

    async def fetch_jobs(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Fetch jobs using Algolia API first, fallback to HTML scraping.
        """
        jobs = []

        # Try Algolia first
        try:
            jobs = await self._fetch_via_algolia()
            if jobs:
                return jobs[:MAX_JOBS_PER_SCRAPE]
        except Exception as e:
            print(f"[YCPlatform] Algolia fetch failed: {e}, falling back to scrape")

        # Fallback: scrape the YC jobs pages
        try:
            jobs = await self._fetch_via_scrape()
        except Exception as e:
            print(f"[YCPlatform] Scrape fallback also failed: {e}")

        return jobs[:MAX_JOBS_PER_SCRAPE]

    async def get_apply_instructions(self) -> Dict[str, Any]:
        """YC-specific apply flow: chat message box."""
        return {
            "method": "browser_chat",
            "steps": [
                "Navigate to the apply_url",
                "Wait for authentication (user should be logged in via saved cookies)",
                "Look for a textarea or text input with placeholder containing 'Start a conversation'",
                "Type the personalized message",
                "Ensure message is at least 50 characters",
                "Look for and check any relocation checkbox if location doesn't match",
                "Click the 'Send' button",
            ],
            "selectors": {
                "message_input": "textarea, [contenteditable], input[type='text']",
                "send_button": "button:has-text('Send'), button[type='submit']",
                "relocate_checkbox": "input[type='checkbox']",
            },
            "constraints": {
                "min_message_length": 50,
                "requires_login": True,
                "login_url": "https://account.ycombinator.com",
            },
        }

    # ── Algolia Fetching ───────────────────────────────────────────────

    async def _get_algolia_key(self) -> Optional[str]:
        """Extract the Algolia search API key from the WAAS page source."""
        if self._algolia_key:
            return self._algolia_key

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{YC_WAAS_BASE_URL}/jobs",
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                    },
                )
                if resp.status_code == 200:
                    text = resp.text
                    # Look for AlgoliaOpts in the page
                    match = re.search(r'AlgoliaOpts\s*=\s*({.*?})', text)
                    if match:
                        opts = json.loads(match.group(1))
                        # Key is base64 encoded
                        import base64
                        key_b64 = opts.get("key", "")
                        decoded = base64.b64decode(key_b64).decode("utf-8")
                        # Extract the actual API key (before any query params)
                        api_key = decoded.split("&")[0] if "&" in decoded else decoded
                        self._algolia_key = api_key
                        return api_key
        except Exception as e:
            print(f"[YCPlatform] Failed to extract Algolia key: {e}")

        return None

    async def _fetch_via_algolia(self) -> List[Dict[str, Any]]:
        """Query Algolia search API for YC startup jobs."""
        api_key = await self._get_algolia_key()
        if not api_key:
            raise Exception("Could not get Algolia API key")

        jobs = []
        algolia_url = f"https://{YC_ALGOLIA_APP_ID}-dsn.algolia.net/1/indexes/*/queries"

        headers = {
            "X-Algolia-Application-Id": YC_ALGOLIA_APP_ID,
            "X-Algolia-API-Key": api_key,
            "Content-Type": "application/json",
        }

        # Search with empty query to get all jobs, paginated
        payload = {
            "requests": [
                {
                    "indexName": "WaaSJobs_production",
                    "params": f"query=&hitsPerPage={MAX_JOBS_PER_SCRAPE}&page=0",
                }
            ]
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(algolia_url, json=payload, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])
                if results:
                    hits = results[0].get("hits", [])
                    for hit in hits:
                        job = self._normalize_algolia_hit(hit)
                        if job:
                            jobs.append(job)

        return jobs

    def _normalize_algolia_hit(self, hit: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Convert an Algolia hit to our standard job format."""
        try:
            job_id = hit.get("id") or hit.get("objectID", "")
            company_slug = hit.get("companySlug", "")
            company_name = hit.get("companyName", "")
            title = hit.get("title", "")

            if not title or not company_name:
                return None

            # Build URLs
            source_url = f"https://www.ycombinator.com/companies/{company_slug}"
            apply_url = hit.get("applyUrl", "")

            return {
                "title": title,
                "company": company_name,
                "company_slug": company_slug,
                "company_batch": hit.get("companyBatch", ""),
                "company_description": hit.get("companyOneLiner", ""),
                "company_logo_url": hit.get("companyLogoUrl", ""),
                "location": hit.get("location", ""),
                "salary": hit.get("salary", ""),
                "job_type": hit.get("jobType", ""),
                "role_type": hit.get("roleType", ""),
                "source_url": source_url,
                "apply_url": apply_url,
                "external_id": str(job_id),
            }
        except Exception:
            return None

    # ── Scrape Fallback ────────────────────────────────────────────────

    async def _fetch_via_scrape(self) -> List[Dict[str, Any]]:
        """
        Scrape jobs from ycombinator.com/jobs role pages.
        Uses Playwright for JS rendering.
        """
        jobs = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )

            try:
                # Scrape the main jobs page
                page = await context.new_page()
                await page.goto(YC_JOBS_BASE_URL, wait_until="networkidle", timeout=20000)
                await asyncio.sleep(2)

                # Scroll to load more
                for _ in range(3):
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(1)

                html = await page.content()
                page_jobs = self._parse_yc_jobs_html(html)
                jobs.extend(page_jobs)

                # Also scrape role-specific pages
                for slug in YC_ROLE_SLUGS:
                    try:
                        role_url = f"{YC_JOBS_BASE_URL}/role/{slug}"
                        await page.goto(role_url, wait_until="networkidle", timeout=15000)
                        await asyncio.sleep(1.5)
                        html = await page.content()
                        role_jobs = self._parse_yc_jobs_html(html)
                        jobs.extend(role_jobs)
                    except Exception as e:
                        print(f"[YCPlatform] Error scraping role {slug}: {e}")

            finally:
                await browser.close()

        # Deduplicate by source_url
        seen = set()
        unique = []
        for job in jobs:
            key = job.get("source_url", "") + job.get("title", "")
            if key not in seen:
                seen.add(key)
                unique.append(job)

        return unique

    def _parse_yc_jobs_html(self, html: str) -> List[Dict[str, Any]]:
        """Parse job listings from YC jobs HTML page."""
        soup = BeautifulSoup(html, "html.parser")
        jobs = []

        # YC job listings are in anchor tags linking to /companies/{slug}/jobs/{id}
        job_links = soup.find_all("a", href=re.compile(r"/companies/.+/jobs/.+"))

        for link in job_links:
            try:
                href = link.get("href", "")
                title = link.get_text(strip=True)

                if not title or not href:
                    continue

                # Extract company slug from URL
                parts = href.split("/")
                company_slug = parts[2] if len(parts) > 2 else ""

                # Try to find parent container for additional info
                parent = link.find_parent("li") or link.find_parent("div")
                company_name = company_slug.replace("-", " ").title()
                location = ""
                salary = ""

                if parent:
                    text = parent.get_text(" ", strip=True)
                    # Try to extract salary (pattern like $80K - $140K)
                    salary_match = re.search(r'\$[\d,]+K?\s*-\s*\$[\d,]+K?', text)
                    if salary_match:
                        salary = salary_match.group()

                full_url = f"https://www.ycombinator.com{href}" if href.startswith("/") else href

                # Build apply URL
                apply_url = f"https://account.ycombinator.com/authenticate?continue=https%3A%2F%2Fwww.workatastartup.com%2Fapplication"

                jobs.append({
                    "title": title,
                    "company": company_name,
                    "company_slug": company_slug,
                    "company_batch": "",
                    "company_description": "",
                    "company_logo_url": "",
                    "location": location,
                    "salary": salary,
                    "job_type": "Fulltime",
                    "role_type": "",
                    "source_url": full_url,
                    "apply_url": apply_url,
                    "external_id": "",
                })
            except Exception:
                continue

        return jobs
