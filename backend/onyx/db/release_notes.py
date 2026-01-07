"""Database functions for release notes functionality."""

from datetime import datetime
from datetime import timezone
from uuid import UUID

from sqlalchemy.orm import Session

from onyx.configs.constants import NotificationType
from onyx.db.models import Notification
from onyx.db.notification import create_notification
from onyx.db.notification import dismiss_notification
from onyx.server.features.release_notes.utils import NOTIFICATION_DESCRIPTION
from onyx.server.features.release_notes.utils import NOTIFICATION_LINK
from onyx.server.features.release_notes.utils import NOTIFICATION_TITLE
from onyx.utils.logger import setup_logger

logger = setup_logger()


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
