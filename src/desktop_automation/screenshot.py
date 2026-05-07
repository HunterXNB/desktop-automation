"""
Screenshot capture and annotation utilities.

Uses the ``mss`` library to capture fast, lossless screenshots of the
entire desktop and provides helpers to annotate images with detection
results for the project deliverables.
"""

import time
from desktop_automation.automation import ensure_desktop_clear
import io
import base64

import mss
from PIL import Image, ImageDraw, ImageFont
from loguru import logger

from desktop_automation.config import SCREEN_WIDTH, SCREEN_HEIGHT


def capture_desktop() -> Image.Image:
    """Capture a full-resolution screenshot of the primary monitor.

    Returns:
        PIL.Image.Image: The captured screenshot as an RGB PIL image.
    """
    with mss.mss() as sct:
        monitor = sct.monitors[1]  # primary monitor
        ensure_desktop_clear()
        time.sleep(0.5)
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    return img


def encode_image_base64(image: Image.Image) -> str:
    """Encode a PIL image as a base64-encoded PNG string.

    Args:
        image: The PIL image to encode.

    Returns:
        A base64-encoded string of the PNG image data.
    """
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def save_annotated_screenshot(
    image: Image.Image,
    coords: tuple[int, int],
    label: str,
    path: str,
) -> None:
    """Draw a crosshair and label at *coords* on *image* and save to *path*.

    This is used to produce the annotated-screenshot deliverables that show
    where the icon was detected.

    Args:
        image: The desktop screenshot.
        coords: ``(x, y)`` pixel coordinates of the detected icon centre.
        label: Text label to draw beside the marker.
        path: File path to save the annotated image to.
    """
    annotated = image.copy()
    draw = ImageDraw.Draw(annotated)

    x, y = coords
    radius = 30

    # Draw a red circle around the detection point
    draw.ellipse(
        [x - radius, y - radius, x + radius, y + radius],
        outline="red",
        width=3,
    )

    # Draw crosshair lines
    cross_len = 20
    draw.line([(x - cross_len, y), (x + cross_len, y)], fill="red", width=2)
    draw.line([(x, y - cross_len), (x, y + cross_len)], fill="red", width=2)

    # Draw text label
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()

    draw.text((x + radius + 5, y - 10), label, fill="red", font=font)

    annotated.save(path)
    logger.success(f"  📸 Annotated screenshot saved to {path}")
