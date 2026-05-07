"""
Visual grounding using OpenAI GPT-4o vision — cascaded grid search.
"""
import json
import time
import string
import cv2
import warnings
import numpy as np
from loguru import logger

# Suppress Torch pin_memory warning when no GPU is found
warnings.filterwarnings("ignore", message=".*'pin_memory' argument is set as true.*")

from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont

from .config import (
    MAX_RETRIES,
    RETRY_DELAY_SECONDS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    SCREENSHOTS_DIR,
    LOCAL_TEMPLATE_PATH
)
from .screenshot import encode_image_base64, capture_desktop

client = OpenAI(api_key=OPENAI_API_KEY)

# ---------------------------------------------------------------------------
# Grid configuration
# ---------------------------------------------------------------------------
GRID_COLS = 6
GRID_ROWS = 6

# ---------------------------------------------------------------------------
# Prompt templates (Untouched as requested)
# ---------------------------------------------------------------------------
COARSE_GRID_PROMPT = """You are a visual grounding assistant. You are given a screenshot of a Windows desktop with a labelled grid overlay.

The grid divides the screen into cells. Each cell has a label like "A1", "B2", etc.
- Rows are labelled A to F from top to bottom.
- Columns are labelled 1 to 6 from left to right.

Your task: Which grid cell contains the **{icon_description}** desktop icon?

Rules:
1. Look for a desktop icon with the text label "{icon_description}" beneath it.
2. Report the grid cell that contains the CENTER of that icon.
3. If the icon spans two cells, pick the cell that contains most of the icon.
4. If you cannot find the icon, respond with {{"cell": "NONE"}}.

Respond with ONLY a JSON object (no extra text):
{{"cell": "<label>"}}
"""

POINT_GRID_PROMPT = """You are a visual grounding assistant. You are given a CROPPED region of a Windows desktop.
Numbered magenta crosshairs have been drawn over the image, marking the center of potential icons.

Your task: Find the **{icon_description}** desktop icon graphic, and report the point ID of the crosshair that is closest to its exact center.

Rules:
1. Find the icon graphic for "{icon_description}".
2. Identify the single magenta crosshair that is positioned nearest to the CENTER of that icon.
3. If multiple matching icons exist, pick the one that represents the main application (avoid shortcuts with arrows if possible, and avoid applications with similar but distinct names like 'Notepad++' unless explicitly asked for).
4. Report the numeric ID of that point.
5. If you cannot find the icon, respond with {{"point_id": -1}}.

Respond with ONLY a JSON object (no extra text):
{{"point_id": <int>}}
"""

VERIFY_PROMPT = """You are a visual verification assistant.

You are given a small cropped region from a Windows desktop screenshot.
The crop is centred on a position where we believe the **{icon_description}** icon is located.

Question: Is the **{icon_description}** icon visible near the CENTER of this cropped image?

Rules:
- The icon MUST have a label that reads "{icon_description}" (or very close).
- Answer ONLY with a JSON object: {{"match": true}} or {{"match": false}}.
"""

# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _cell_bounds(cell_label: str, img_w: int, img_h: int) -> tuple[int, int, int, int] | None:
    """Convert cell label to pixel bounds."""
    if len(cell_label) < 2: return None
    row_char, col_str = cell_label[0].upper(), cell_label[1:]
    row_labels = list(string.ascii_uppercase[:GRID_ROWS])
    if row_char not in row_labels or not col_str.isdigit(): return None
    r, c = row_labels.index(row_char), int(col_str) - 1
    if c < 0 or c >= GRID_COLS: return None
    cw, ch = img_w / GRID_COLS, img_h / GRID_ROWS
    return (int(c * cw), int(r * ch), int((c + 1) * cw), int((r + 1) * ch))


def _draw_grid(image: Image.Image) -> Image.Image:
    """Draw a labelled grid overlay on image."""
    img = image.copy()
    draw = ImageDraw.Draw(img)
    cell_w, cell_h = img.width / GRID_COLS, img.height / GRID_ROWS
    
    font_size = max(14, min(32, int(min(cell_w, cell_h) * 0.2)))
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    row_labels = list(string.ascii_uppercase[:GRID_ROWS])
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            label = f"{row_labels[r]}{c + 1}"
            bounds = _cell_bounds(label, img.width, img.height)
            x0, y0, x1, y1 = bounds
            
            # Draw cell border (white for better contrast on dark backgrounds)
            draw.rectangle([x0, y0, x1, y1], outline="white", width=1)
            
            lx, ly = x0 + 5, y0 + 5
            # Draw label with stroke instead of solid box to avoid hiding icons
            draw.text((lx, ly), label, fill="white", font=font, stroke_width=2, stroke_fill="black")
    return img


def _detect_text_anchors(image: Image.Image) -> list[tuple[int, int]]:
    """Use EasyOCR to find text top-center coordinates."""
    import easyocr
    reader = easyocr.Reader(['en'], gpu=False, verbose=False)
    cv_img = np.array(image)
    results = reader.readtext(cv_img)
    points = []
    for (bbox, text, prob) in results:
        tl, tr = bbox[0], bbox[1]
        cx, cy = int((tl[0] + tr[0]) / 2), max(0, int(tl[1] - 10))
        points.append((cx, cy))
    return points or [(image.width // 2, image.height // 2)]


def _draw_anchor_marks(image: Image.Image) -> tuple[Image.Image, list[tuple[int, int]]]:
    """Draw SoM anchors on detected text."""
    img = image.copy()
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    points = _detect_text_anchors(img)
    for point_id, (x, y) in enumerate(points):
        size = 4
        draw.line([x - size, y, x + size, y], fill="magenta", width=1)
        draw.line([x, y - size, x, y + size], fill="magenta", width=1)
        draw.text((x + 3, y - 14), str(point_id), fill="magenta", font=font, stroke_width=1, stroke_fill="black")
    return img, points

def _ask_vision(prompt: str, image: Image.Image, max_tokens: int = 100, detail: str = "high") -> str | None:
    """API call to GPT-4o vision."""
    base64_img = encode_image_base64(image)
    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_img}",
                            "detail": detail,
                        }
                    }
                ]
            }],
            max_tokens=max_tokens,
            temperature=0.0,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        logger.warning(f"  ⚠️  API call failed: {exc}")
        return None


def _parse_json(raw: str) -> dict | None:
    """Parse JSON with markdown stripping."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try: return json.loads(text)
    except: return None


# ---------------------------------------------------------------------------
# Public API (Grounding Process Logging Untouched)
# ---------------------------------------------------------------------------
def verify_icon_at_position(screenshot: Image.Image, x: int, y: int, icon_description: str = "Notepad") -> bool:
    """Confirm icon presence at (x,y)."""
    margin = 80
    crop = screenshot.crop((max(0, x-margin), max(0, y-margin), min(screenshot.width, x+margin), min(screenshot.height, y+margin)))
    raw = _ask_vision(VERIFY_PROMPT.format(icon_description=icon_description), crop, max_tokens=50)
    if not raw: return False
    logger.info(f"  🔎 Verification response: {raw}")
    data = _parse_json(raw)
    return bool(data and data.get("match", False))


def locate_icon(screenshot: Image.Image, icon_description: str = "Notepad") -> tuple[int, int] | None:
    """Full two-stage grounding process."""
    for attempt in range(1, MAX_RETRIES + 1):
        logger.info(f"  🔍 Grounding attempt {attempt}/{MAX_RETRIES} — looking for '{icon_description}' …")
        
        # Stage 1: Grid
        gridded = _draw_grid(screenshot)
        gridded.save(SCREENSHOTS_DIR / f"grid_attempt_{attempt}.png")
        
        # Use "high" detail for Stage 1 to ensure small icons are visible on high-res screens
        raw1 = _ask_vision(COARSE_GRID_PROMPT.format(icon_description=icon_description), gridded, detail="high")
        if not raw1:
            time.sleep(RETRY_DELAY_SECONDS); continue

        logger.info(f"  📨 Stage 1 response: {raw1}")
        data1 = _parse_json(raw1)
        if not data1 or "cell" not in data1 or data1["cell"] == "NONE":
            logger.warning(f"  ⚠️  Grid lookup failed (attempt {attempt})."); time.sleep(RETRY_DELAY_SECONDS); continue

        cell = str(data1["cell"]).strip().upper()
        bounds = _cell_bounds(cell, SCREEN_WIDTH, SCREEN_HEIGHT)
        if not bounds:
            logger.warning(f"  ⚠️  Invalid cell '{cell}'."); time.sleep(RETRY_DELAY_SECONDS); continue

        logger.info(f"  📍 Stage 1: icon is in cell {cell} → bounds {bounds}")

        # Stage 2: Points
        x0, y0, x1, y1 = bounds
        cell_w, cell_h = x1 - x0, y1 - y0
        mx, my = int(cell_w * 0.5), int(cell_h * 0.5)
        crop_rect = (max(0, x0-mx), max(0, y0-my), min(screenshot.width, x1+mx), min(screenshot.height, y1+my))
        crop = screenshot.crop(crop_rect)
        marked_crop, points = _draw_anchor_marks(crop)
        marked_crop.save(SCREENSHOTS_DIR / f"debug_som_{attempt}.png")

        raw2 = _ask_vision(POINT_GRID_PROMPT.format(icon_description=icon_description), marked_crop)
        if not raw2:
            time.sleep(RETRY_DELAY_SECONDS); continue

        logger.info(f"  📨 Stage 2 response: {raw2}")
        data2 = _parse_json(raw2)
        if not data2 or "point_id" not in data2:
            time.sleep(RETRY_DELAY_SECONDS); continue

        pid = int(data2["point_id"])
        if pid < 0 or pid >= len(points):
            time.sleep(RETRY_DELAY_SECONDS); continue

        cx, cy = points[pid]
        px, py = crop_rect[0] + cx, crop_rect[1] + cy
        logger.info(f"  📍 Stage 2: Point ID {pid} mapped to → screen ({px}, {py})")

        if verify_icon_at_position(screenshot, px, py, icon_description):
            logger.success(f"  ✅ Verified — icon is at ({px}, {py}).")
            return (px, py)
        
        logger.error(f"  ❌ Verification failed at ({px}, {py}).")
        time.sleep(RETRY_DELAY_SECONDS)

    logger.error("  ❌ Could not locate icon after all retries.")
    return None


def locate_via_template() -> tuple[int, int] | None:
    """Template matching with Canny edges."""
    if not LOCAL_TEMPLATE_PATH.exists(): return None
    logger.info(f"  🔍 Checking for cached template match ({LOCAL_TEMPLATE_PATH.name}) …")
    try:
        tmpl = cv2.imread(str(LOCAL_TEMPLATE_PATH), cv2.IMREAD_GRAYSCALE)
        scr = cv2.cvtColor(np.array(capture_desktop()), cv2.COLOR_RGB2GRAY)
        res = cv2.matchTemplate(cv2.Canny(scr, 50, 150), cv2.Canny(tmpl, 50, 150), cv2.TM_CCOEFF_NORMED)
        _, val, _, loc = cv2.minMaxLoc(res)
        if val > 0.55:
            px, py = int(loc[0] + tmpl.shape[1]/2), int(loc[1] + tmpl.shape[0]/2)
            logger.success(f"  ✅ Template matched! (Confidence: {val:.2f}) Icon is at ({px}, {py}).")
            return (px, py)
    except Exception as e:
        logger.error(f"  ⚠️  Template match error: {e}")
    return None


def update_template(screenshot: Image.Image, x: int, y: int) -> None:
    """Save new icon template."""
    margin = 60
    screenshot.crop((max(0, x-margin), max(0, y-margin), min(screenshot.width, x+margin), min(screenshot.height, y+margin))).save(LOCAL_TEMPLATE_PATH)
    logger.success(f"  💾 Saved template: {LOCAL_TEMPLATE_PATH}")
