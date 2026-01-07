"""Pydantic models for release notes API."""

from datetime import datetime

from pydantic import BaseModel


class ReleaseNotesResponse(BaseModel):
    """Response model for GET /api/release-notes. Also used internally for caching."""

    content: str  # Parsed markdown content
    latest_version: str | None  # Version string from first Update tag (e.g., "v2.6.0")
    fetched_at: datetime
    cooldown_remaining: int = 0  # Seconds until next refresh allowed


class ReleaseNotesRefreshResponse(BaseModel):
    """Response model for POST /api/release-notes/refresh."""

    success: bool
    message: str
    cooldown_remaining: int  # Seconds until next refresh allowed


class HasNewResponse(BaseModel):
    """Response model for GET /api/release-notes/has-new."""

    has_new: bool
