"""Diagnostics for milon care (personal data and tokens redacted)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from . import MilonConfigEntry
from .const import CONF_AUID, CONF_REFRESH_TOKEN

TO_REDACT = {
    CONF_EMAIL,
    CONF_REFRESH_TOKEN,
    CONF_AUID,
    "auid",
    "firstname",
    "lastname",
    "username",
    "birthdate",
    "email",
    "push_token",
    "profile_image",
    "profile_image_signature",
    "banner_image",
    "banner_image_signature",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MilonConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    training = data.training
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "profile": async_redact_data(data.profile, TO_REDACT),
        "studio_count": len(data.studios),
        "studio_keys": sorted({k for s in data.studios for k in s}),
        "record_count": data.record_count,
        "session_count": len(training.sessions),
        "session_days": [
            {"day": s.day.isoformat(), "records": len(s.sets), "devices": s.devices}
            for s in training.sessions[-30:]
        ],
        # Structure of the latest session only, values kept for unit checks.
        "last_session": [s.as_dict() for s in training.last.sets]
        if training.last
        else [],
        "body_age": data.body_age,
        "strength_shape": type(data.raw_strength).__name__,
        "errors": data.errors,
    }
