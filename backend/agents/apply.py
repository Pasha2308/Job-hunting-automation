"""
ApplyAgent — Automated Application Submission Agent.
Handles the YC "Start a conversation" application flow via browser automation.
"""
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional

from playwright.async_api import async_playwright, Page, BrowserContext
from sqlmodel import Session, select

from agents.base import BaseAgent, AgentResult, StatusCallback
from config import BROWSER_PROFILE_DIR, APPLY_DELAY_SECONDS
from database import get_sync_session
from models import Job, Application, JobStatus, UserProfile
from platforms.yc import YCPlatform


class ApplyAgent(BaseAgent):
    """
    Automates job application submission.
    
    For YC: Opens visible browser, navigates to apply URL, generates
    personalized message using LLM, fills the chat box, and submits.
    
    Smart features:
    - Persistent browser profile (login once, reuse cookies)
    - LLM-generated unique messages per company
    - Adapts to page layout variations
    - Screenshots on failure for debugging
    """

    name = "apply"
    description = "Automates job application submission via browser"

    def __init__(self, pipeline_run_id: str = "", status_callback: StatusCallback = None):
        super().__init__(pipeline_run_id, status_callback)
        self.yc_platform = YCPlatform()

    async def execute(self, **kwargs) -> AgentResult:
        """
        Apply to all selected jobs (status=selected).
        Can also accept specific job_ids via kwargs.
        """
        result = AgentResult()
        job_ids = kwargs.get("job_ids", [])

        session = get_sync_session()
        try:
            if job_ids:
                jobs = [session.get(Job, jid) for jid in job_ids]
                jobs = [j for j in jobs if j is not None]
            else:
                jobs = session.exec(
                    select(Job).where(Job.status == JobStatus.SELECTED.value)
                ).all()

            if not jobs:
                self.log("📭 No selected jobs to apply to")
                result.success = True
                result.data = {"applied": 0, "failed": 0}
                return result

            self.log(f"🚀 Applying to {len(jobs)} jobs...")

            # Load profile
            profile = session.exec(select(UserProfile)).first()

        finally:
            session.close()

        # Launch browser with persistent profile
        applied = 0
        failed = 0

        async with async_playwright() as p:
            # Use persistent context to keep cookies
            user_data_dir = str(BROWSER_PROFILE_DIR / "yc_session")
            Path(user_data_dir).mkdir(parents=True, exist_ok=True)

            context = await p.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,  # Visible browser for user monitoring
                args=["--start-maximized"],
                viewport={"width": 1280, "height": 800},
            )

            try:
                for i, job in enumerate(jobs):
                    self.log(f"📝 [{i+1}/{len(jobs)}] Applying: {job.title} @ {job.company}")

                    try:
                        success = await self._apply_to_job(context, job, profile)
                        if success:
                            applied += 1
                            self.log(f"✅ Applied to {job.company}")
                        else:
                            failed += 1
                            self.log(f"⚠️ Could not apply to {job.company}")
                    except Exception as e:
                        failed += 1
                        self.log(f"❌ Error applying to {job.company}: {e}")

                    # Delay between applications
                    if i < len(jobs) - 1:
                        await asyncio.sleep(APPLY_DELAY_SECONDS)

            finally:
                await context.close()

        result.success = True
        result.data = {"applied": applied, "failed": failed, "total": len(jobs)}
        self.log(f"🏁 Apply complete: {applied} applied, {failed} failed")
        return result

    # ── Core Apply Logic ───────────────────────────────────────────────

    async def _apply_to_job(self, context: BrowserContext, job: Job, profile: Optional[UserProfile]) -> bool:
        """Apply to a single job via browser."""
        page = await context.new_page()

        try:
            # Navigate to the apply URL
            apply_url = job.apply_url
            if not apply_url:
                apply_url = job.source_url

            self.log(f"  🌐 Navigating to {apply_url[:80]}...")
            await page.goto(apply_url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(3)

            # Check if we need to login
            current_url = page.url
            if "authenticate" in current_url or "login" in current_url:
                self.log("  🔐 Login required. Waiting for user to log in...")
                # Wait up to 120 seconds for the user to complete login
                try:
                    await page.wait_for_url(
                        lambda url: "authenticate" not in url and "login" not in url,
                        timeout=120000
                    )
                    self.log("  ✅ Login detected, continuing...")
                    await asyncio.sleep(3)
                except Exception:
                    self.log("  ⏰ Login timeout. Skipping this job.")
                    return False

            # Generate personalized message
            message = await self._generate_message(job, profile)
            if not message or len(message) < 50:
                self.log("  ⚠️ Generated message too short, using fallback")
                message = await self._generate_fallback_message(job)

            # Find and fill the message input
            filled = await self._fill_message(page, message)
            if not filled:
                self.log("  ⚠️ Could not find message input, trying adaptive approach...")
                filled = await self._adaptive_fill(page, message)

            if not filled:
                self.log("  ❌ Could not fill message input on any attempt")
                return False

            # Handle relocation checkbox if present
            await self._handle_relocation_checkbox(page)

            # Click send
            sent = await self._click_send(page)
            if not sent:
                self.log("  ⚠️ Could not click send automatically. Please review and click manually.")
                await asyncio.sleep(10)  # Give user time to review

            # Record the application
            self._record_application(job, message)
            return True

        except Exception as e:
            self.log(f"  💥 Error: {e}")
            # Take a screenshot for debugging
            try:
                screenshot_path = BROWSER_PROFILE_DIR / f"error_{job.company_slug}_{job.id}.png"
                await page.screenshot(path=str(screenshot_path))
                self.log(f"  📸 Screenshot saved: {screenshot_path}")
            except Exception:
                pass
            return False

        finally:
            await page.close()

    # ── Message Generation ─────────────────────────────────────────────

    async def _generate_message(self, job: Job, profile: Optional[UserProfile]) -> Optional[str]:
        """Generate a personalized application message using LLM."""
        bio = profile.bio if profile else "Startup founder and operator. Scaled TuneWave to ₹1.5 Cr ARR."
        grill_context = ""
        if profile and profile.grill_answers:
            # Pick most relevant grill answers
            relevant_keys = [
                "motivation.why_startups", "edge_cases.why_hire_you",
                "experience.biggest_achievement", "startups.zero_to_one",
                "edge_cases.founder_message",
            ]
            for key in relevant_keys:
                if key in profile.grill_answers:
                    grill_context += f"\n- {key.split('.')[-1]}: {profile.grill_answers[key]}"

        # Use the pre-generated pitch from FilterAgent if available
        pitch_context = f"\nPre-generated pitch: {job.personalized_pitch}" if job.personalized_pitch else ""

        prompt = f"""You are writing a SHORT, genuine message to apply to a job at a YC startup.
This is for the "Work at a Startup" platform where you send a direct message to the company team.

CRITICAL RULES:
- Must be 50-200 characters (the platform requires at least 50)
- Sound HUMAN, not robotic or template-y
- Reference something SPECIFIC about the company
- Show genuine interest and relevant experience
- Do NOT use generic phrases like "I'm excited about the opportunity"
- Do NOT use bullet points or formatting
- Write as if you're starting a real conversation

COMPANY: {job.company}
COMPANY DESCRIPTION: {job.company_description}
COMPANY BATCH: {job.company_batch}
ROLE: {job.title}
LOCATION: {job.location}

ABOUT THE APPLICANT (Mohammed Pasha):
{bio}
{pitch_context}
{grill_context}

Write the message now. Just the message text, nothing else."""

        return await self.llm_call(prompt, response_format="text", temperature=0.8)

    async def _generate_fallback_message(self, job: Job) -> str:
        """Generate a safe fallback message without LLM."""
        return (
            f"Hi! I'm Pasha — I helped scale TuneWave to ₹1.5Cr ARR and contributed to a successful exit. "
            f"I advise 7+ startups and work as a VC Scout at LvlUp Ventures. "
            f"I'd love to bring my startup operations and AI systems experience to the {job.title} role at {job.company}."
        )

    # ── Browser Interaction ────────────────────────────────────────────

    async def _fill_message(self, page: Page, message: str) -> bool:
        """Try to find and fill the message textarea."""
        selectors = [
            "textarea",
            "[contenteditable='true']",
            "input[type='text']",
            ".message-input",
            "[data-testid*='message']",
            "[placeholder*='conversation']",
            "[placeholder*='share']",
        ]

        for selector in selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    # Check if it's visible and interactable
                    is_visible = await element.is_visible()
                    if is_visible:
                        await element.click()
                        await asyncio.sleep(0.3)
                        await element.fill(message)
                        self.log(f"  ✏️ Message filled via: {selector}")
                        return True
            except Exception:
                continue

        return False

    async def _adaptive_fill(self, page: Page, message: str) -> bool:
        """
        If standard selectors fail, use LLM to analyze the page and find the input.
        This is what makes the agent 'smart' — it adapts to layout changes.
        """
        try:
            # Get page text content for LLM analysis
            page_text = await page.evaluate("document.body.innerText")
            page_text_sample = page_text[:2000]

            prompt = f"""Analyze this page content from a job application site.
The user needs to find a text input field to type a message to the company.

Page content:
{page_text_sample}

Based on the page content, what CSS selector would likely target the message input field?
Return ONLY the CSS selector string, nothing else. For example: textarea.message-box"""

            selector = await self.llm_call(prompt, response_format="text", temperature=0.1)
            if selector:
                selector = selector.strip().strip("'\"")
                element = await page.query_selector(selector)
                if element:
                    await element.click()
                    await element.fill(message)
                    self.log(f"  🧠 Adaptive fill succeeded with: {selector}")
                    return True
        except Exception:
            pass

        return False

    async def _handle_relocation_checkbox(self, page: Page):
        """Check the relocation checkbox if it appears."""
        try:
            # Look for checkbox related to relocation
            checkboxes = await page.query_selector_all("input[type='checkbox']")
            for cb in checkboxes:
                parent = await cb.evaluate_handle("el => el.parentElement")
                parent_text = await parent.evaluate("el => el.innerText || el.textContent")
                if parent_text and ("relocat" in parent_text.lower() or "location" in parent_text.lower()):
                    is_checked = await cb.is_checked()
                    if not is_checked:
                        await cb.check()
                        self.log("  ☑️ Checked relocation preference")
                    break
        except Exception:
            pass

    async def _click_send(self, page: Page) -> bool:
        """Click the Send button."""
        selectors = [
            "button:has-text('Send')",
            "button[type='submit']",
            "button:has-text('Submit')",
            "button:has-text('Apply')",
            "[data-testid*='send']",
            "[data-testid*='submit']",
        ]

        for selector in selectors:
            try:
                button = await page.query_selector(selector)
                if button:
                    is_visible = await button.is_visible()
                    is_enabled = await button.is_enabled()
                    if is_visible and is_enabled:
                        await button.click()
                        self.log(f"  🚀 Clicked send via: {selector}")
                        await asyncio.sleep(2)
                        return True
            except Exception:
                continue

        return False

    # ── Record Application ─────────────────────────────────────────────

    def _record_application(self, job: Job, message: str):
        """Save application record to DB and update job status."""
        session = get_sync_session()
        try:
            # Update job status
            db_job = session.get(Job, job.id)
            if db_job:
                db_job.status = JobStatus.APPLIED.value
                session.add(db_job)

            # Create application record
            app = Application(
                job_id=job.id,
                message_sent=message,
                status=JobStatus.APPLIED.value,
            )
            session.add(app)
            session.commit()
        except Exception as e:
            session.rollback()
            self.log(f"  ⚠️ Failed to record application: {e}")
        finally:
            session.close()
