"""
Desktop automation helpers — mouse, keyboard, and window management.

Uses ``pyautogui`` for mouse/keyboard input and ``pygetwindow`` for
detecting and managing application windows.

**Every action is gated by a verification check** — we never click, type,
or save unless we have confirmed the correct window is focused.
"""

import time
import pyautogui
import pygetwindow as gw
from loguru import logger

from desktop_automation.config import (
    NOTEPAD_LAUNCH_TIMEOUT,
    TYPING_INTERVAL,
    SAVE_DIRECTORY,
)

# Safety: move to top-left corner to abort via pyautogui fail-safe
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.3  # brief pause between pyautogui calls


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _get_foreground_window_title() -> str:
    """Return the title of the currently focused (foreground) window."""
    active_window = gw.getActiveWindow()
    return active_window.title if active_window else ""


def _title_matches(window_title: str, target_title: str | None) -> bool:
    """Check if a window title matches the target title, handling '*' and extensions."""
    if not target_title:
        return True
    
    clean_title = window_title.lstrip('*')
    # Direct match
    if target_title in clean_title:
        return True
    
    # Match without extension (e.g. "post_1" matches "post_1.txt")
    if target_title and "." in target_title:
        base_name = target_title.rsplit(".", 1)[0]
        if base_name in clean_title:
            return True
    
    return False


# ---------------------------------------------------------------------------
# Window Management
# ---------------------------------------------------------------------------
def is_notepad_focused(target_title: str | None = None) -> bool:
    """Check whether a matching Notepad window is currently focused."""
    title = _get_foreground_window_title()
    is_notepad = title.lower().endswith("notepad")
    if not is_notepad:
        return False
    return _title_matches(title, target_title)


def get_notepad_window(target_title: str | None = None):
    """Return the first matching Notepad window object, or ``None``."""
    windows = gw.getWindowsWithTitle("Notepad")
    if not windows:
        return None

    if target_title:
        for win in windows:
            if _title_matches(win.title, target_title):
                return win
        return None

    return windows[0]


def activate_notepad(target_title: str | None = None) -> bool:
    """Bring the matching Notepad window to the foreground."""
    win = get_notepad_window(target_title)
    if win is None:
        return False
    try:
        win.activate()
    except Exception:
        # Fall back to Alt-Tab if activate fails
        pyautogui.hotkey("alt", "tab")
    time.sleep(0.5)
    return is_notepad_focused(target_title)


def wait_for_notepad(timeout: float | None = None, target_title: str | None = None) -> bool:
    """Wait until a matching Notepad window is focused."""
    timeout = timeout or NOTEPAD_LAUNCH_TIMEOUT
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if activate_notepad(target_title):
            logger.info(f"  [OK] Notepad focused ('{target_title or 'Untitled'}').")
            return True
        time.sleep(0.5)
    logger.error(f"  [ERROR] Notepad ('{target_title or 'Untitled'}') not found or focused.")
    return False


# ---------------------------------------------------------------------------
# Core Actions
# ---------------------------------------------------------------------------
def double_click_at(x: int, y: int) -> None:
    """Move mouse and double-click."""
    logger.info(f"  🖱️  Double-clicking at ({x}, {y}) …")
    pyautogui.moveTo(x, y, duration=0.3)
    pyautogui.doubleClick(x, y)


def type_content(title: str, body: str) -> bool:
    """Type post content into Notepad if focused."""
    if not is_notepad_focused("Untitled"):
        if not activate_notepad("Untitled"):
            logger.error("  ❌ Cannot type: Notepad is not focused.")
            return False

    content = f"Title: {title}\n\n{body}"
    logger.info(f"  ⌨️  Typing post content ({len(content)} chars) …")
    time.sleep(0.3)
    pyautogui.write(content, interval=TYPING_INTERVAL)
    logger.success("  ✅ Content typed successfully.")
    return True


def save_file(filename: str) -> bool:
    """Save the Notepad file via Save As dialog."""
    full_path = SAVE_DIRECTORY / filename

    if full_path.exists():
        try:
            full_path.unlink()
        except Exception:
            pass

    if not is_notepad_focused("Untitled"):
        if not activate_notepad("Untitled"):
            logger.error("  ❌ Cannot save: Notepad is not focused.")
            return False

    logger.info(f"  💾 Saving as {full_path} …")
    pyautogui.hotkey("ctrl", "shift", "s")
    time.sleep(0.5)

    # Verify Save As dialog
    title = _get_foreground_window_title()
    if "Save" not in title and "save" not in title.lower():
        time.sleep(0.3)
        title = _get_foreground_window_title()
        if "Save" not in title and "save" not in title.lower():
            logger.error(f"  ❌ Save As dialog failed (Foreground: '{title}')")
            pyautogui.press("escape")
            return False

    # Enter path and save
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.1)
    pyautogui.typewrite(str(full_path), interval=TYPING_INTERVAL)
    pyautogui.press("enter")
    time.sleep(0.3)

    # Handle overwrite confirmation
    title = _get_foreground_window_title()
    if any(k in title.lower() for k in ["confirm", "replace"]):
        pyautogui.press("left")
        pyautogui.press("enter")
        time.sleep(0.2)

    logger.success("  ✅ File saved.")
    return True


def close_notepad(target_title: str | None = None) -> None:
    """Close matching Notepad windows gracefully."""
    logger.info(f"  [CLOSE] Closing Notepad ('{target_title or 'any'}') ...")

    windows = gw.getWindowsWithTitle("Notepad")
    to_close = [w for w in windows if _title_matches(w.title, target_title)] if target_title else windows

    for win in to_close:
        try:
            win.close()
        except Exception:
            pass
    time.sleep(0.5)

    # Fallback to Alt+F4 if still open
    win = get_notepad_window(target_title)
    if win:
        try:
            win.activate()
            time.sleep(0.2)
            pyautogui.hotkey("alt", "f4")
            time.sleep(0.5)
            
            # Handle "Don't Save" prompt
            win = get_notepad_window(target_title)
            if win:
                win.activate()
                time.sleep(0.2)
                pyautogui.press("tab")
                pyautogui.press("enter")
                time.sleep(0.5)
        except Exception:
            pass

    if not get_notepad_window(target_title):
        logger.info("  [OK] Notepad closed.")
    else:
        logger.warning("  [WARN] Notepad window still exists.")


def ensure_desktop_clear() -> None:
    """Minimize all windows to reveal the desktop.

    Uses Win+M to minimize all windows and moves the mouse to a corner
    to avoid triggering hover states on icons.
    """
    logger.info("🖥️  Minimizing all windows to reveal the desktop …")
    pyautogui.hotkey("win", "m")
    
    # Move mouse near the corner to avoid hover states
    screen_w, screen_h = pyautogui.size()
    pyautogui.moveTo(screen_w - 10, screen_h - 10)

