"""API endpoints for release notes."""

from datetime import datetime
from datetime import timezone

from fastapi import APIRouter
from fastapi import Depends
from fastapi import HTTPException
from sqlalchemy.orm import Session

from onyx.auth.users import current_user
from onyx.configs.constants import NotificationType
from onyx.db.engine.sql_engine import get_session
from onyx.db.models import Notification
from onyx.db.models import User
from onyx.server.features.release_notes.constants import AUTO_REFRESH_THRESHOLD_SECONDS
from onyx.server.features.release_notes.constants import REFRESH_COOLDOWN_SECONDS
from onyx.server.features.release_notes.models import HasNewResponse
from onyx.server.features.release_notes.models import ReleaseNotesRefreshResponse
from onyx.server.features.release_notes.models import ReleaseNotesResponse
from onyx.server.features.release_notes.service import check_has_new_release_notes
from onyx.server.features.release_notes.service import create_release_notes_notification
from onyx.server.features.release_notes.service import get_cached_release_notes
from onyx.server.features.release_notes.service import mark_release_notes_viewed
from onyx.server.features.release_notes.service import refresh_release_notes
from onyx.utils.logger import setup_logger

logger = setup_logger()

router = APIRouter(prefix="/release-notes")


def _is_cache_older_than(fetched_at: datetime, threshold_seconds: int) -> bool:
    """Check if cache age exceeds the given threshold in seconds."""
    age = datetime.now(timezone.utc) - fetched_at
    return age.total_seconds() > threshold_seconds


def _get_cooldown_remaining(fetched_at: datetime) -> int:
    """Calculate seconds remaining until refresh is allowed."""
    age_seconds = (datetime.now(timezone.utc) - fetched_at).total_seconds()
    remaining = REFRESH_COOLDOWN_SECONDS - int(age_seconds)
    return max(0, remaining)


@router.get("")
def get_release_notes(
    user: User | None = Depends(current_user),
    db_session: Session = Depends(get_session),
) -> ReleaseNotesResponse:
    """
    Get the cached release notes. Auto-refreshes if stale.
    Also marks the release notes as viewed by the current user.
    """
    cached = get_cached_release_notes()

    # Auto-refresh if no cache or cache is old
    if cached is None or _is_cache_older_than(
        cached.fetched_at, AUTO_REFRESH_THRESHOLD_SECONDS
    ):
        try:
            cached = refresh_release_notes(force=False)
        except Exception as e:
            logger.error(f"Failed to refresh release notes: {e}")
            if cached is None:
                raise HTTPException(
                    status_code=503,
                    detail="Issue retrieving release notes from GitHub. Please visit https://docs.onyx.app/changelog",
                )

    # Mark as viewed for notifications (dismiss any pending notification)
    if user and cached:
        mark_release_notes_viewed(user.id, db_session, cached.latest_version)

    # Include cooldown remaining so frontend can initialize button state
    return ReleaseNotesResponse(
        content=cached.content,
        latest_version=cached.latest_version,
        fetched_at=cached.fetched_at,
        cooldown_remaining=_get_cooldown_remaining(cached.fetched_at),
    )


@router.post("/refresh")
def refresh_release_notes_manual(
    user: User | None = Depends(current_user),
    db_session: Session = Depends(get_session),
) -> ReleaseNotesRefreshResponse:
    """
    Manually refresh the release notes from GitHub.
    Has a cooldown to prevent API abuse.
    """
    cached = get_cached_release_notes()

    if cached and not _is_cache_older_than(cached.fetched_at, REFRESH_COOLDOWN_SECONDS):
        seconds_remaining = REFRESH_COOLDOWN_SECONDS - int(
            (datetime.now(timezone.utc) - cached.fetched_at).total_seconds()
        )
        return ReleaseNotesRefreshResponse(
            success=False,
            message=f"Please wait {seconds_remaining} seconds before refreshing again",
            cooldown_remaining=max(0, seconds_remaining),
        )

    try:
        refresh_release_notes(force=True)
        return ReleaseNotesRefreshResponse(
            success=True,
            message="Release notes refreshed successfully",
            cooldown_remaining=REFRESH_COOLDOWN_SECONDS,
        )
    except Exception as e:
        logger.error(f"Manual refresh failed: {e}")
        return ReleaseNotesRefreshResponse(
            success=False,
            message="Failed to refresh release notes. GitHub may be unreachable.",
            cooldown_remaining=0,
        )


@router.get("/has-new")
def has_new_release_notes(
    user: User | None = Depends(current_user),
    db_session: Session = Depends(get_session),
) -> HasNewResponse:
    """
    Check if there are new release notes since the user last viewed.
    Used for notification badge.

    Compares the user's last viewed version (stored in notification additional_data)
    with the cached latest_version to determine if there's newer content.
    """
    if not user:
        return HasNewResponse(has_new=False)

    # Check if user already has an undismissed notification
    if check_has_new_release_notes(user.id, db_session):
        return HasNewResponse(has_new=True)

    # Get cached release notes to check for new content
    cached = get_cached_release_notes()
    if not cached or not cached.latest_version:
        return HasNewResponse(has_new=False)

    # Get user's notification (including dismissed) to check last viewed version
    notification = (
        db_session.query(Notification)
        .filter(
            Notification.user_id == user.id,
            Notification.notif_type == NotificationType.RELEASE_NOTES,
        )
        .first()
    )

    if not notification:
        # First time user - create notification and return has_new=True
        create_release_notes_notification(user.id, cached.latest_version, db_session)
        return HasNewResponse(has_new=True)

    # User has seen release notes before - compare versions
    last_viewed_version = None
    if (
        notification.additional_data
        and "latest_version" in notification.additional_data
    ):
        last_viewed_version = notification.additional_data["latest_version"]

    if last_viewed_version is None or cached.latest_version != last_viewed_version:
        # There's newer content - create/update notification
        create_release_notes_notification(user.id, cached.latest_version, db_session)
        return HasNewResponse(has_new=True)

    return HasNewResponse(has_new=False)
