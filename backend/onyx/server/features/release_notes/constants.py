"""Constants for release notes/in-app changelog feature."""

# GitHub source
GITHUB_RAW_URL = (
    "https://raw.githubusercontent.com/onyx-dot-app/documentation/main/changelog.mdx"
)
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

# Auto-refresh threshold: 4 hours
AUTO_REFRESH_THRESHOLD_SECONDS = 4 * 3600

# Notification content
NOTIFICATION_TITLE = "A new version of Onyx is available!"
NOTIFICATION_DESCRIPTION = "Check out the release notes here."
NOTIFICATION_LINK = "/chat/release-notes"
