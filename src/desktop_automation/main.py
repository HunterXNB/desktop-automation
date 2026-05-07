"""
Main entry point — orchestrates the full desktop-automation workflow.
"""

import sys
import platform
import time
import warnings
import pyautogui
from loguru import logger

# Suppress Torch pin_memory warning when no GPU is found
warnings.filterwarnings("ignore", message=".*'pin_memory' argument is set as true.*")

from desktop_automation.config import (
    SAVE_DIRECTORY,
    MAX_RETRIES,
    RETRY_DELAY_SECONDS,
    SCREENSHOTS_DIR,
    OPENAI_API_KEY,
    SCREEN_WIDTH,
    SCREEN_HEIGHT
)
from desktop_automation.screenshot import capture_desktop, save_annotated_screenshot
from desktop_automation.grounding import locate_icon, locate_via_template, update_template
from desktop_automation.automation import (
    double_click_at,
    wait_for_notepad,
    type_content,
    save_file,
    close_notepad,
    ensure_desktop_clear,
)
from desktop_automation.api import fetch_posts

# Global interaction configuration
pyautogui.PAUSE = 0.05


# Configure Loguru
logger.remove()
logger.add(sys.stderr, format="<level>{message}</level>", colorize=True)


def locate_and_launch_notepad(screenshot_save_path: str | None = None) -> bool:
    """Capture screenshot, locate Notepad, click, and wait."""
    # 1. Template matching
    coords = locate_via_template()
    if coords:
        ensure_desktop_clear()
        time.sleep(0.3)
        double_click_at(*coords)
        if wait_for_notepad(timeout=3.0, target_title="Untitled"):
            return True
        logger.warning("  ⚠️ Template matched but failed to launch Notepad. Falling back to grounding.")

    # 2. GPT-4o grounding
    for attempt in range(1, MAX_RETRIES + 1):
        logger.info(f"\n🔄 Launch attempt {attempt}/{MAX_RETRIES}")
        screenshot = capture_desktop()
        coords = locate_icon(screenshot, icon_description="Notepad")
        
        if coords:
            if screenshot_save_path:
                save_annotated_screenshot(screenshot, coords, "Notepad icon", screenshot_save_path)
            
            ensure_desktop_clear()
            double_click_at(*coords)
            if wait_for_notepad(target_title="Untitled"):
                update_template(screenshot, coords[0], coords[1])
                return True
        
        logger.warning("  ⚠️  Notepad did not launch, retrying …")
        time.sleep(RETRY_DELAY_SECONDS)

    return False


def process_post(post: dict, screenshot_save_path: str | None = None) -> bool:
    """Process a single blog post."""
    post_id, title, body = post["id"], post["title"], post["body"]
    filename = f"post_{post_id}.txt"

    logger.info(f"\n{'='*60}")
    logger.info(f"📝 Processing post {post_id}: {title[:50]}…")
    logger.info(f"{'='*60}")

    if not locate_and_launch_notepad(screenshot_save_path):
        return False

    if not type_content(title, body):
        close_notepad("Untitled")
        return False

    if not save_file(filename):
        close_notepad("Untitled")
        return False

    close_notepad(filename)
    logger.success(f"  ✅ Post {post_id} saved as {filename}")
    return True


def main() -> None:
    """Run the workflow."""
    try:
        # Windows UTF-8 support for emoji
        if platform.system() == "Windows":
            import io
            if isinstance(sys.stdout, io.TextIOWrapper):
                sys.stdout.reconfigure(encoding='utf-8')

        if platform.system() != "Windows":
            logger.error("❌ This application is designed for Windows only.")
            return

        logger.info("=" * 60)
        logger.info("  Vision-Based Desktop Automation")
        logger.info("  Dynamic Icon Grounding with GPT-4o")
        logger.info("=" * 60)

        if not OPENAI_API_KEY:
            logger.error("❌ OPENAI_API_KEY not found in .env.")
            sys.exit(1)

        logger.info(f"🖥️  Screen resolution: {SCREEN_WIDTH}×{SCREEN_HEIGHT}")
        logger.info(f"📁 Output directory: {SAVE_DIRECTORY}")

        posts = fetch_posts()
        SAVE_DIRECTORY.mkdir(parents=True, exist_ok=True)

        successful = 0
        for i, post in enumerate(posts,start=1):
            # Deliverables: annotated screenshots for posts 1, 5, 10
            shot_path = SCREENSHOTS_DIR / f"detection_post_{post['id']}.png" if i in (1, 5, 10) else None
            
            if process_post(post, shot_path):
                successful += 1

        logger.info(f"\n{'='*60}")
        logger.success(f"  ✅ Done! {successful}/{len(posts)} posts processed successfully.")
        logger.info(f"  📁 Files saved to: {SAVE_DIRECTORY}")
        logger.info(f"  📸 Screenshots saved to: {SCREENSHOTS_DIR}")
        logger.info(f"{'='*60}")
    except KeyboardInterrupt:
        logger.warning("\n\n🛑 Execution interrupted by user. Exiting …")
        sys.exit(0)
    except pyautogui.FailSafeException:
        logger.warning("\n\n🛑 Fail-safe triggered (mouse at corner). Exiting …")
        sys.exit(0)


if __name__ == "__main__":
    main()
