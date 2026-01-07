"""Service layer for release notes functionality.

Uses Redis for caching release notes content and the Notification system
for tracking user views.
"""

import re
from datetime import datetime
from datetime import timezone
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from onyx.configs.constants import NotificationType
from onyx.db.models import Notification
from onyx.db.notification import create_notification
from onyx.db.notification import dismiss_notification
from onyx.redis.redis_pool import get_shared_redis_client
from onyx.server.features.release_notes.constants import FETCH_TIMEOUT
from onyx.server.features.release_notes.constants import GITHUB_RAW_URL
from onyx.server.features.release_notes.constants import NOTIFICATION_DESCRIPTION
from onyx.server.features.release_notes.constants import NOTIFICATION_LINK
from onyx.server.features.release_notes.constants import NOTIFICATION_TITLE
from onyx.server.features.release_notes.constants import REDIS_CACHE_TTL
from onyx.server.features.release_notes.constants import REDIS_KEY_CONTENT
from onyx.server.features.release_notes.constants import REDIS_KEY_ETAG
from onyx.server.features.release_notes.constants import REDIS_KEY_FETCHED_AT
from onyx.server.features.release_notes.constants import REDIS_KEY_LATEST_VERSION
from onyx.server.features.release_notes.models import ReleaseNotesResponse
from onyx.utils.logger import setup_logger

logger = setup_logger()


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
        content_str = content.decode("utf-8") if isinstance(content, bytes) else content
        fetched_at_decoded = (
            fetched_at_str.decode("utf-8")
            if isinstance(fetched_at_str, bytes)
            else fetched_at_str
        )

        # Get optional latest_version
        latest_version_bytes = redis_client.get(REDIS_KEY_LATEST_VERSION)
        latest_version: str | None = None
        if latest_version_bytes:
            latest_version = (
                latest_version_bytes.decode("utf-8")
                if isinstance(latest_version_bytes, bytes)
                else latest_version_bytes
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


def _get_cached_etag() -> str | None:
    """Get the cached GitHub ETag from Redis."""
    redis_client = get_shared_redis_client()
    try:
        etag = redis_client.get(REDIS_KEY_ETAG)
        if etag:
            return etag.decode("utf-8") if isinstance(etag, bytes) else etag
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
            GITHUB_RAW_URL,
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
            # Fallthrough to fetch if cache is somehow empty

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


def _normalize_url(url: str) -> str:
    """Convert relative URLs to absolute GitHub raw URLs for consistency."""
    if url.startswith("/"):
        return f"https://raw.githubusercontent.com/onyx-dot-app/documentation/main{url}"
    return url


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


def mark_release_notes_viewed(
    user_id: UUID, db_session: Session, latest_version: str | None = None
) -> None:
    """
    Mark that a user has viewed the release notes.

    If a notification exists, dismiss it.
    If no notification exists, create one (dismissed) to track what version they've seen.
    """
    # Check for any existing notification (dismissed or not)
    existing = (
        db_session.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.notif_type == NotificationType.RELEASE_NOTES,
        )
        .first()
    )

    if existing:
        if not existing.dismissed:
            dismiss_notification(existing, db_session)
        # Update fields to ensure they have the correct values
        existing.title = NOTIFICATION_TITLE
        existing.description = NOTIFICATION_DESCRIPTION
        if latest_version:
            existing.additional_data = {
                "latest_version": latest_version,
                "link": NOTIFICATION_LINK,
            }

        logger.debug("Existing release notes notification was updated.")
        db_session.commit()
    else:
        # Create a dismissed notification to track what version they've seen
        additional_data = {"link": NOTIFICATION_LINK}
        if latest_version:
            additional_data["latest_version"] = latest_version

        now = datetime.now(timezone.utc)
        notification = Notification(
            user_id=user_id,
            notif_type=NotificationType.RELEASE_NOTES,
            title=NOTIFICATION_TITLE,
            description=NOTIFICATION_DESCRIPTION,
            dismissed=True,
            first_shown=now,
            last_shown=now,
            additional_data=additional_data,
        )
        db_session.add(notification)
        db_session.commit()

        logger.debug("New release notes notification was created.")


def check_has_new_release_notes(user_id: UUID, db_session: Session) -> bool:
    """
    Check if there are new release notes since user last viewed.
    Returns True if user has an undismissed RELEASE_NOTES notification.
    """
    # Query directly for this user's undismissed release notes notification
    notification = (
        db_session.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.notif_type == NotificationType.RELEASE_NOTES,
            Notification.dismissed == False,  # noqa: E712
        )
        .first()
    )

    logger.debug(f"User {user_id} has active release notes notification")

    return notification is not None


def create_release_notes_notification(
    user_id: UUID,
    latest_version: str | None,
    db_session: Session,
) -> None:
    """
    Create or update a RELEASE_NOTES notification for a user.
    The additional_data stores the latest_version so we can track
    which version they were notified about.

    If an undismissed notification already exists, update it with the new version
    instead of creating a duplicate.
    """
    additional_data: dict[str, str] = {"link": NOTIFICATION_LINK}
    if latest_version:
        additional_data["latest_version"] = latest_version

    # Check for any existing undismissed RELEASE_NOTES notification
    existing = (
        db_session.query(Notification)
        .filter(
            Notification.user_id == user_id,
            Notification.notif_type == NotificationType.RELEASE_NOTES,
            Notification.dismissed == False,  # noqa: E712
        )
        .first()
    )

    if existing:
        # Update the existing notification with the new version
        existing.additional_data = additional_data
        existing.title = NOTIFICATION_TITLE
        existing.description = NOTIFICATION_DESCRIPTION
        existing.last_shown = datetime.now(timezone.utc)
        db_session.commit()
        return

    # Create a new notification if none exists
    create_notification(
        user_id=user_id,
        notif_type=NotificationType.RELEASE_NOTES,
        db_session=db_session,
        title=NOTIFICATION_TITLE,
        description=NOTIFICATION_DESCRIPTION,
        additional_data=additional_data,
    )

    logger.debug(f"Release notes notification was created for user {user_id}.")
