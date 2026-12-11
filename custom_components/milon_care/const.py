"""Constants for the milon care integration."""
from __future__ import annotations

DOMAIN = "milon_care"

# Keycloak realm used by the milonME NEXT app.
AUTH_BASE = "https://login.milongroup.com/realms/milon/protocol/openid-connect"
TOKEN_URL = f"{AUTH_BASE}/token"
LOGOUT_URL = f"{AUTH_BASE}/logout"
CLIENT_ID = "milon-member"
SCOPE = "openid offline_access"

# Member API used by the milonME NEXT app.
API_BASE = "https://care.milongroup.com/memberapi/v1"
API_VERSION = "1.0.0"

CONF_REFRESH_TOKEN = "refresh_token"
CONF_AUID = "auid"
CONF_SCAN_INTERVAL = "scan_interval"

# Training data only changes after a workout, so poll gently.
DEFAULT_SCAN_INTERVAL = 3600  # seconds
MIN_SCAN_INTERVAL = 600  # seconds

# Device catalogue changes rarely.
DEVICE_TYPES_MAX_AGE = 24 * 3600  # seconds
