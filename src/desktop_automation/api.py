"""
JSONPlaceholder API client.

Fetches blog-post data from the public JSONPlaceholder REST API for use
in the desktop-automation workflow.
"""

import time
from curl_cffi import requests
from loguru import logger

from desktop_automation.config import JSONPLACEHOLDER_URL, POST_LIMIT, MAX_RETRIES, RETRY_DELAY_SECONDS


def fetch_posts(limit: int | None = None) -> list[dict]:
    """Fetch blog posts from the JSONPlaceholder API.

    Args:
        limit: Maximum number of posts to return. Defaults to
            ``config.POST_LIMIT`` (10).

    Returns:
        A list of post dictionaries, each containing at least
        ``"id"``, ``"title"``, and ``"body"`` keys.

    Raises:
        SystemExit: If the API is unreachable after a reasonable timeout.
    """
    limit = limit or POST_LIMIT

    logger.info(f"📡 Fetching {limit} posts from JSONPlaceholder API …")
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # Use curl-cffi to mimic Chrome and bypass potential server blocks
            response = requests.get(JSONPLACEHOLDER_URL, timeout=10, impersonate="chrome")
            response.raise_for_status()
            break
        except Exception as exc:
            if attempt == MAX_RETRIES:
                logger.error(f"❌ Failed to fetch posts from API after {MAX_RETRIES} attempts: {exc}")
                logger.error("   Please check your internet connection and try again.")
                raise SystemExit(1) from exc
            
            logger.warning(f"  ⚠️  API fetch failed (attempt {attempt}/{MAX_RETRIES}). Retrying in {RETRY_DELAY_SECONDS}s ...")
            time.sleep(RETRY_DELAY_SECONDS)

    posts = response.json()[:limit]
    logger.success(f"✅ Fetched {len(posts)} posts successfully.")
    return posts
