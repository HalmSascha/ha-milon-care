"""DataUpdateCoordinator for the milon care integration."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MilonAuthError, MilonCareClient, MilonError
from .const import (
    CONF_AUID,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_TYPES_MAX_AGE,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .parser import (
    StrengthValue,
    TrainingSummary,
    body_age,
    build_device_catalogue,
    last_day_rows,
    paired_studios,
    strength_test_values,
    strength_values,
    summarize,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class MilonData:
    profile: dict[str, Any]
    studios: list[dict[str, Any]]
    training: TrainingSummary
    body_age: dict[str, Any]
    record_count: int
    strength: dict[str, StrengthValue] = field(default_factory=dict)
    # The two sources of `strength`, kept for polls where one of them fails.
    strength_latest: dict[str, StrengthValue] = field(default_factory=dict)
    strength_tests: dict[str, StrengthValue] = field(default_factory=dict)
    raw_strength: Any = None
    raw_strength_tests: Any = None
    raw_last_day: list[dict[str, Any]] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)


class MilonCoordinator(DataUpdateCoordinator[MilonData]):
    """Polls profile, studio pairing, training records and body age."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: MilonCareClient
    ) -> None:
        self.client = client
        self.auid: int = entry.data[CONF_AUID]
        self._catalogue: dict[int, dict[str, Any]] = {}
        self._catalogue_fetched = 0.0
        scan = max(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            MIN_SCAN_INTERVAL,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan),
        )

    def _language(self) -> str:
        lang = (self.hass.config.language or "en").lower()
        return "de_de" if lang.startswith("de") else "en_gb"

    async def _optional(self, path: str, errors: dict[str, str]) -> Any:
        """Fetch an endpoint whose failure must not break the whole update."""
        try:
            return await self.client.async_get(path)
        except MilonAuthError:
            raise
        except MilonError as err:
            errors[path.split("/")[0]] = str(err)
            _LOGGER.debug("Optional endpoint failed: %s", err)
            return None

    async def _async_update_data(self) -> MilonData:
        errors: dict[str, str] = {}
        try:
            profile = await self.client.async_get("profile")
            stats = await self.client.async_get("stats")
            if (
                not self._catalogue
                or time.monotonic() - self._catalogue_fetched > DEVICE_TYPES_MAX_AGE
            ):
                types = await self._optional("device/deviceTypes", errors)
                if types is not None:
                    self._catalogue = build_device_catalogue(types)
                    self._catalogue_fetched = time.monotonic()
            studios = await self._optional("studio/getPairedUserStudioInfo", errors)
            ages = await self._optional(f"bodyAge/read/{self.auid}", errors)
            strength = await self._optional(f"strength/{self.auid}", errors)
            tests = await self._optional(f"ikm-tests/trends/{self.auid}", errors)
        except MilonAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except MilonError as err:
            raise UpdateFailed(str(err)) from err

        training = summarize(
            stats,
            self._catalogue,
            dt_util.get_default_time_zone(),
            self._language(),
        )
        if strength is None and self.data:
            # Endpoint failed this time: keep the values of the last poll.
            strength_latest = self.data.strength_latest
        else:
            strength_latest = strength_values(
                strength,
                self._catalogue,
                dt_util.get_default_time_zone(),
                self._language(),
            )
        if tests is None and self.data:
            strength_tests = self.data.strength_tests
        else:
            strength_tests = strength_test_values(
                tests, self._catalogue, self._language()
            )
        return MilonData(
            profile=profile if isinstance(profile, dict) else {},
            studios=paired_studios(studios),
            training=training,
            body_age=body_age(ages),
            record_count=sum(len(s.sets) for s in training.sessions),
            # `strength` wins where both have a value, it knows the exact time.
            strength={**strength_tests, **strength_latest},
            strength_latest=strength_latest,
            strength_tests=strength_tests,
            raw_strength=strength,
            raw_strength_tests=tests,
            raw_last_day=last_day_rows(stats, dt_util.get_default_time_zone()),
            errors=errors,
        )
