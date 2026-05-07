"""
Configuration constants for the desktop automation project.

All configurable values are centralized here for easy modification.
Screen dimensions are detected dynamically at runtime.
"""

import os
import ctypes
import mss
from pathlib import Path
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Path configuration
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
env_path = PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=env_path)

ASSETS_DIR = PROJECT_ROOT / "assets"
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"

# Create necessary directories
ASSETS_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

# Application paths
LOCAL_TEMPLATE_PATH = ASSETS_DIR / "notepad_template.png"
SAVE_DIRECTORY = Path.home() / "Desktop" / "tjm-project"

# ---------------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------------
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL: str = "gpt-4o"

# ---------------------------------------------------------------------------
# System / Environment
# ---------------------------------------------------------------------------
try:
    ctypes.windll.user32.SetProcessDPIAware()
except (AttributeError, OSError):
    pass

with mss.mss() as sct:
    primary_monitor = sct.monitors[1]
    SCREEN_WIDTH: int = primary_monitor["width"]
    SCREEN_HEIGHT: int = primary_monitor["height"]

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
USE_LOCAL_API: bool = os.getenv("USE_LOCAL_API", "True").lower() == "true"
LOCAL_API_URL: str = "http://localhost:3000/posts"
REMOTE_API_URL: str = "https://jsonplaceholder.typicode.com/posts"

JSONPLACEHOLDER_URL: str = LOCAL_API_URL if USE_LOCAL_API else REMOTE_API_URL
POST_LIMIT: int = 10

# ---------------------------------------------------------------------------
# Retry / timing
# ---------------------------------------------------------------------------
MAX_RETRIES: int = 3
RETRY_DELAY_SECONDS: float = 1.0
NOTEPAD_LAUNCH_TIMEOUT: float = 10.0
TYPING_INTERVAL: float = 0.005
