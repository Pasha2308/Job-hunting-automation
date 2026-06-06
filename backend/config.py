"""
Centralized configuration for the Job Hunt Multi-Agent System.
"""
import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
BROWSER_PROFILE_DIR = BASE_DIR / "browser_profiles"
BROWSER_PROFILE_DIR.mkdir(exist_ok=True)
RESUME_PATH = BASE_DIR.parent / "Pasha Resume.md"

# ── Database ───────────────────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'jobpilot.db'}")

# ── Vertex AI / Gemini ─────────────────────────────────────────────────
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# ── User Profile Defaults (from resume) ───────────────────────────────
USER_NAME = "Mohammed Pasha"
USER_EMAIL = "pashapasha8138@gmail.com"
USER_PHONE = "+91 7993901255"
USER_LOCATION = "Hyderabad, India"
USER_LINKEDIN = "https://linkedin.com/in/pasha23"
USER_GITHUB = "https://github.com/Pasha2308"
USER_PORTFOLIO = "https://pasha23.in"

# ── Target Roles ───────────────────────────────────────────────────────
TARGET_ROLES = [
    "Founder's Office Associate",
    "Chief of Staff Associate",
    "Founder's Office Intern",
    "Executive Office Associate",
    "Strategic Projects Associate",
    "Product Associate",
    "Associate Product Manager",
    "Product Operations Associate",
    "Product Strategy Associate",
    "AI Product Associate",
    "Product Analyst",
    "Business Operations Associate",
    "Startup Operations Manager",
    "Revenue Operations Associate",
    "Program Manager",
    "Operations Lead",
    "Growth Operations Associate",
    "VC Scout",
    "Investment Analyst",
    "Platform Associate",
    "Community Associate",
    "Portfolio Support Associate",
    "Accelerator Program Associate",
    "Prompt Engineer",
    "Growth Associate",
    "Growth Analyst",
    "GTM Associate",
    "Partnerships Associate",
    "Ecosystem Associate",
]

# Keywords extracted from target roles for fuzzy matching
ROLE_KEYWORDS = [
    "founder", "chief of staff", "executive", "strategic",
    "product", "apm", "operations", "strategy", "ai product",
    "business operations", "startup operations", "revenue operations",
    "program manager", "operations lead", "growth", "vc scout",
    "investment analyst", "platform", "community", "portfolio",
    "accelerator", "prompt engineer", "gtm", "partnerships",
    "ecosystem", "analyst", "associate",
]

# ── Target Locations ──────────────────────────────────────────────────
TARGET_LOCATIONS = [
    # India — any state
    "India", "Hyderabad", "Bengaluru", "Bangalore", "Mumbai", "Delhi",
    "Chennai", "Pune", "Gurgaon", "Noida", "Kolkata",
    # Need sponsorship countries
    "United States", "US", "USA", "New York", "San Francisco",
    "Los Angeles", "Austin", "Seattle", "Chicago", "Boston",
    "Canada", "Toronto", "Vancouver",
    "United Kingdom", "UK", "London",
    "Germany", "Berlin", "Munich",
    "Netherlands", "Amsterdam",
    "France", "Paris",
    "Sweden", "Stockholm",
    "Ireland", "Dublin",
    "Singapore",
    "Australia", "Sydney", "Melbourne",
    "New Zealand", "Auckland",
    # Always matches
    "Remote", "Anywhere", "Global",
]

# ── YC / Work at a Startup Config ────────────────────────────────────
YC_ALGOLIA_APP_ID = "45BWZJ1SGC"
YC_JOBS_BASE_URL = "https://www.ycombinator.com/jobs"
YC_WAAS_BASE_URL = "https://www.workatastartup.com"
YC_AUTH_BASE_URL = "https://account.ycombinator.com"

# Role slugs on ycombinator.com/jobs/role/{slug}
YC_ROLE_SLUGS = [
    "product-manager",
    "operations",
    "marketing",
    "sales-manager",
    "support",
]

# ── Agent Settings ─────────────────────────────────────────────────────
MATCH_SCORE_THRESHOLD = 55        # Minimum score to show on dashboard
MATCH_STRONG_THRESHOLD = 75       # Score for "Strong Match" label
MAX_JOBS_PER_SCRAPE = 100         # Maximum jobs to fetch per discovery run
APPLY_DELAY_SECONDS = 3           # Delay between applications
LLM_RETRY_ATTEMPTS = 2           # Number of retries for LLM calls
LLM_TIMEOUT_SECONDS = 30         # Timeout for LLM calls
