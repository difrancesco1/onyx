"""Utility functions for release notes functionality.

Uses Redis for caching release notes content.
"""

import re
from datetime import datetime
from datetime import timezone

import httpx

from onyx.redis.redis_pool import get_shared_redis_client
from onyx.server.features.release_notes.models import ReleaseNotesResponse
from onyx.utils.logger import setup_logger

logger = setup_logger()


# ============================================================================
# Constants
# ============================================================================

# GitHub source
GITHUB_DOCUMENTATION_BLOB_URL = (
    "https://github.com/onyx-dot-app/documentation/blob/main/"
)
GITHUB_CHANGELOG_RAW_URL = f"{GITHUB_DOCUMENTATION_BLOB_URL}changelog.mdx"

FETCH_TIMEOUT = 60.0

# Redis keys (in shared namespace)
REDIS_KEY_PREFIX = "release_notes:"
REDIS_KEY_CONTENT = f"{REDIS_KEY_PREFIX}content"
REDIS_KEY_LATEST_VERSION = f"{REDIS_KEY_PREFIX}latest_version"
REDIS_KEY_FETCHED_AT = f"{REDIS_KEY_PREFIX}fetched_at"
REDIS_KEY_ETAG = f"{REDIS_KEY_PREFIX}etag"

# Cache TTL: 24 hours (content is refreshed more frequently, but this is a safety net)
REDIS_CACHE_TTL = 60 * 60 * 24

# Cooldown: 5 minutes between manual refreshes
REFRESH_COOLDOWN_SECONDS = 3

# Auto-refresh threshold: 1 hour
AUTO_REFRESH_THRESHOLD_SECONDS = 3600

# Notification content
# TODO: default messages should be centralized near notification code
# This notification's text should be more dynamic based on the version number
NOTIFICATION_TITLE = "A new version of Onyx is available!"
NOTIFICATION_DESCRIPTION = "Check out the release notes here."
NOTIFICATION_LINK = "/chat/release-notes"


# ============================================================================
# Public API Functions
# ============================================================================


def get_cached_release_notes() -> ReleaseNotesResponse | None:
    """Get the cached release notes from Redis."""
    redis_client = get_shared_redis_client()

    try:
        content = redis_client.get(REDIS_KEY_CONTENT)
        fetched_at_str = redis_client.get(REDIS_KEY_FETCHED_AT)

        if not content or not fetched_at_str:
            logger.debug("No cached release notes found")
            return None

        # Decode bytes to strings
        content_str: str = (
            content.decode("utf-8") if isinstance(content, bytes) else str(content)
        )
        fetched_at_decoded: str = (
            fetched_at_str.decode("utf-8")
            if isinstance(fetched_at_str, bytes)
            else str(fetched_at_str)
        )

        # Get optional latest_version
        latest_version_bytes = redis_client.get(REDIS_KEY_LATEST_VERSION)
        latest_version: str | None = None
        if latest_version_bytes:
            latest_version = (
                latest_version_bytes.decode("utf-8")
                if isinstance(latest_version_bytes, bytes)
                else str(latest_version_bytes)
            )

        logger.debug("Found cached release notes.")
        return ReleaseNotesResponse(
            content=content_str,
            latest_version=latest_version,
            fetched_at=datetime.fromisoformat(fetched_at_decoded),
        )
    except Exception as e:
        logger.error(f"Failed to get cached release notes from Redis: {e}")
        return None


def refresh_release_notes(force: bool = False) -> ReleaseNotesResponse:
    """
    Fetch release notes from GitHub and update cache.
    Uses conditional requests with ETag when not forcing.
    """
    headers: dict[str, str] = {}

    if not force:
        etag = _get_cached_etag()
        if etag:
            headers["If-None-Match"] = etag

    try:
        response = httpx.get(
            GITHUB_CHANGELOG_RAW_URL,
            headers=headers,
            timeout=FETCH_TIMEOUT,
            follow_redirects=True,
        )

        if response.status_code == 304:
            logger.debug("304 Not Modified response from GitHub for release notes.")
            # Not modified, just update fetched_at timestamp
            _update_fetched_at()
            cached = get_cached_release_notes()
            if cached:
                return cached
            # Cache is unexpectedly empty after 304, force a full re-fetch
            # (304 responses have no body, so we can't process them)
            logger.warning(
                "Received 304 Not Modified but cache is empty. Forcing full re-fetch."
            )
            return refresh_release_notes(force=True)

        response.raise_for_status()
        raw_content = response.text
        new_etag = response.headers.get("ETag")

    except httpx.HTTPError as e:
        logger.error(f"Failed to fetch release notes from GitHub: {e}")
        raise

    # Parse MDX to Markdown
    parsed_content = _parse_mdx_to_markdown(raw_content)
    latest_version = _extract_latest_version(raw_content)

    # Save to Redis
    _save_release_notes_to_cache(parsed_content, latest_version, new_etag)

    return ReleaseNotesResponse(
        content=parsed_content,
        latest_version=latest_version,
        fetched_at=datetime.now(timezone.utc),
    )


# ============================================================================
# Cache Operations (Redis)
# ============================================================================


def _get_cached_etag() -> str | None:
    """Get the cached GitHub ETag from Redis."""
    redis_client = get_shared_redis_client()
    try:
        etag = redis_client.get(REDIS_KEY_ETAG)
        if etag:
            return etag.decode("utf-8") if isinstance(etag, bytes) else str(etag)
        return None
    except Exception as e:
        logger.error(f"Failed to get cached etag from Redis: {e}")
        return None


def _save_release_notes_to_cache(
    content: str,
    latest_version: str | None,
    etag: str | None,
) -> None:
    """Save release notes to Redis cache."""
    redis_client = get_shared_redis_client()
    now = datetime.now(timezone.utc)

    try:
        # Note: Not using pipeline because TenantRedis doesn't prefix keys in pipelines
        redis_client.set(REDIS_KEY_CONTENT, content, ex=REDIS_CACHE_TTL)
        redis_client.set(REDIS_KEY_FETCHED_AT, now.isoformat(), ex=REDIS_CACHE_TTL)

        if latest_version:
            redis_client.set(
                REDIS_KEY_LATEST_VERSION, latest_version, ex=REDIS_CACHE_TTL
            )

        if etag:
            redis_client.set(REDIS_KEY_ETAG, etag, ex=REDIS_CACHE_TTL)

        logger.debug("Cached release notes in Redis.")
    except Exception as e:
        logger.error(f"Failed to cache release notes to Redis: {e}")


def _update_fetched_at() -> None:
    """Update only the fetched_at timestamp (for 304 Not Modified responses)."""
    redis_client = get_shared_redis_client()
    now = datetime.now(timezone.utc)

    try:
        redis_client.set(REDIS_KEY_FETCHED_AT, now.isoformat(), ex=REDIS_CACHE_TTL)
        logger.debug("Updated release notes fetched_at in Redis.")
    except Exception as e:
        logger.error(f"Failed to update fetched_at in Redis: {e}")


# ============================================================================
# MDX Parsing Utilities
# ============================================================================

# TODO (whuang): Instead of parsing MDX to markdown, we should parse to JSON
# then build standard/refreshed components from the data instead of using ReactMarkdown


def _parse_mdx_to_markdown(mdx_content: str) -> str:
    """
    Convert MDX to plain Markdown by stripping/converting JSX components.
    """
    content = mdx_content

    # Remove MDX frontmatter
    content = re.sub(r"^---\n.*?\n---\n", "", content, flags=re.DOTALL)

    # Convert <Update> components to markdown sections
    # <Update label="v2.6.0" description="December 30th, 2025"> -> ## v2.6.0\n\n_December 30th, 2025_
    content = re.sub(
        r'<Update\s+label="([^"]+)"\s+description="([^"]+)"[^>]*>',
        r"## \1\n\n_\2_\n\n",
        content,
    )
    content = re.sub(r"</Update>", "", content)

    # Remove duplicate version headers that appear right after the date line
    # The content inside Update tags often starts with "## vX.X.X" which duplicates our generated header
    # Account for potential whitespace/indentation before the duplicate header
    content = re.sub(r"(_[^_]+_\n+)\s*(## v[\d.]+\s*\n+)", r"\1", content)

    # Convert callout tags to blockquotes
    content = _convert_callout_tags_to_blockquotes(content)

    # Convert self-closing img tags to markdown images
    def convert_img(match: re.Match[str]) -> str:
        src = match.group(1)
        normalized_src = _normalize_url(src)
        return f"![]({normalized_src})"

    content = re.sub(r'<img\s+[^>]*src="([^"]+)"[^>]*/?\s*>', convert_img, content)

    # Remove className attributes from remaining tags
    content = re.sub(r'className="[^"]*"', "", content)

    # Remove any remaining JSX self-closing tags (like <Spacer />)
    content = re.sub(r"<[A-Z][a-zA-Z]*\s*[^>]*/\s*>", "", content)

    # Remove any remaining JSX component tags (opening and closing)
    content = re.sub(r"</?[A-Z][a-zA-Z]*[^>]*>", "", content)

    # Remove import statements
    content = re.sub(r"^import\s+.*$", "", content, flags=re.MULTILINE)

    # Clean up multiple newlines (more than 3 in a row)
    content = re.sub(r"\n{4,}", "\n\n\n", content)

    # Clean up leading/trailing whitespace
    content = content.strip()

    return content


def _extract_latest_version(mdx_content: str) -> str | None:
    """
    Extract the version string from the most recent release notes entry.
    Looks for the first Update component's label attribute.
    """
    # The MDX uses <Update label="v2.6.0" description="December 30th, 2025">
    # Extract the first (most recent) version from label attribute
    update_pattern = r'<Update\s+label="([^"]+)"'
    match = re.search(update_pattern, mdx_content)

    if match:
        return match.group(1)

    return None


def _convert_callout_tags_to_blockquotes(content: str) -> str:
    """Convert XML-like callout tags to markdown blockquotes."""
    callout_tags = {
        "Warning": "⚠️",
        "Note": "ℹ️",
        "Tip": "💡",
        "Info": "ℹ️",
        "Check": "✅",
        "Danger": "❌",
        "Callout": "💡",
    }
    for tag in callout_tags:
        # Convert opening tag: <Tag> -> \n> **Tag:**
        content = re.sub(rf"<{tag}>", rf"\n{callout_tags[tag]} **{tag}:** ", content)
        # Convert closing tag: </Tag> -> \n
        content = re.sub(rf"</{tag}>", "\n", content)
    return content


def _normalize_url(url: str) -> str:
    """Convert relative URLs to absolute GitHub raw URLs for consistency."""
    if url.startswith("/"):
        return f"{GITHUB_DOCUMENTATION_BLOB_URL}{url}"
    return url
