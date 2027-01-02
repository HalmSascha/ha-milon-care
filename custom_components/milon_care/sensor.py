"""Sensors for milon care."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength, UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import MilonConfigEntry
from .coordinator import MilonCoordinator, MilonData
from .entity import MilonEntity

MAX_SETS_ATTRIBUTE = 40


@dataclass(frozen=True, kw_only=True)
class MilonSensorDescription(SensorEntityDescription):
    value_fn: Callable[[MilonData], Any]
    attrs_fn: Callable[[MilonData], dict[str, Any]] | None = None
    # Unit in "years", written in the language of the Home Assistant instance.
    # HA would show UnitOfTime.YEARS as "y", and translated units are always
    # taken from English, so they cannot give German users "Jahre".
    age_unit: bool = False


AGE_UNITS = {"de": "Jahre", "en": "years"}


def _last(data: MilonData):
    return data.training.last


def _last_attrs(data: MilonData) -> dict[str, Any]:
    session = data.training.last
    if not session:
        return {}
    return {
        "date": session.day.isoformat(),
        "start": session.start.isoformat(),
        "end": session.end.isoformat(),
        "sets": [s.as_dict() for s in session.sets[:MAX_SETS_ATTRIBUTE]],
    }


SENSORS: tuple[MilonSensorDescription, ...] = (
    MilonSensorDescription(
        key="last_training",
        translation_key="last_training",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: _last(d).end if _last(d) else None,
        attrs_fn=_last_attrs,
    ),
    MilonSensorDescription(
        key="last_training_devices",
        translation_key="last_training_devices",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _last(d).devices if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_volume",
        translation_key="last_training_volume",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _last(d).volume if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_max_weight",
        translation_key="last_training_max_weight",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _last(d).max_weight if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_energy",
        translation_key="last_training_energy",
        native_unit_of_measurement="kcal",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda d: _last(d).energy_kcal if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_reps",
        translation_key="last_training_reps",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _last(d).reps if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_duration",
        translation_key="last_training_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: _last(d).duration if _last(d) else None,
    ),
    MilonSensorDescription(
        key="last_training_distance",
        translation_key="last_training_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _last(d).distance if _last(d) else None,
    ),
    MilonSensorDescription(
        key="trainings_7d",
        translation_key="trainings_7d",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.training.sessions_since(dt_util.now(), 7),
    ),
    MilonSensorDescription(
        key="trainings_30d",
        translation_key="trainings_30d",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.training.sessions_since(dt_util.now(), 30),
    ),
    MilonSensorDescription(
        key="trainings_total",
        translation_key="trainings_total",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: len(d.training.sessions),
    ),
    MilonSensorDescription(
        key="bio_age",
        translation_key="bio_age",
        age_unit=True,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda d: d.body_age.get("bio_age"),
        attrs_fn=lambda d: {"age": d.body_age.get("age")} if d.body_age else {},
    ),
    MilonSensorDescription(
        key="muscle_age",
        translation_key="muscle_age",
        age_unit=True,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda d: d.body_age.get("muscle_age"),
        attrs_fn=lambda d: {"muscle_groups": d.body_age.get("muscle_groups")}
        if d.body_age
        else {},
    ),
    MilonSensorDescription(
        key="cardio_age",
        translation_key="cardio_age",
        age_unit=True,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda d: d.body_age.get("cardio_age"),
    ),
    MilonSensorDescription(
        key="mobility_age",
        translation_key="mobility_age",
        age_unit=True,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda d: d.body_age.get("mobility_age"),
    ),
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MilonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(MilonSensor(coordinator, desc) for desc in SENSORS)

    # One weight sensor per device/exercise, created as soon as it shows up in
    # the training records. Gives a long-term statistic per machine, which is
    # what you need to see whether strength holds while body weight drops.
    known: set[str] = set()

    @callback
    def _add_device_sensors() -> None:
        if not coordinator.data:
            return
        new = [
            MilonDeviceWeightSensor(coordinator, key)
            for key, rec in coordinator.data.training.latest_per_device.items()
            if key not in known and rec.category == "s"
        ]
        for sensor in new:
            known.add(sensor.device_key)
        if new:
            async_add_entities(new)

    _add_device_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_device_sensors))

    # One strength sensor per machine milon has a measurement for. That is the
    # case as soon as the studio has set up the machine, before any training.
    known_strength: set[str] = set()

    @callback
    def _add_strength_sensors() -> None:
        if not coordinator.data:
            return
        new = [key for key in coordinator.data.strength if key not in known_strength]
        if new:
            known_strength.update(new)
            async_add_entities(MilonStrengthSensor(coordinator, key) for key in new)

    _add_strength_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_strength_sensors))


class MilonSensor(MilonEntity, SensorEntity):
    entity_description: MilonSensorDescription

    def __init__(
        self, coordinator: MilonCoordinator, description: MilonSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.age_unit:
            lang = (self.hass.config.language or "en").split("-")[0].lower()
            return AGE_UNITS.get(lang, AGE_UNITS["en"])
        return super().native_unit_of_measurement

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class MilonDeviceWeightSensor(MilonEntity, SensorEntity):
    """Most recent average weight on one machine/exercise."""

    _attr_translation_key = "device_weight"
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: MilonCoordinator, device_key: str) -> None:
        super().__init__(coordinator, f"weight_{_slug(device_key)}")
        self.device_key = device_key
        self._attr_translation_placeholders = {"device": device_key}

    def _record(self):
        return self.coordinator.data.training.latest_per_device.get(self.device_key)

    @property
    def native_value(self) -> Any:
        rec = self._record()
        return rec.weight if rec else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        rec = self._record()
        return rec.as_dict() if rec else None


class MilonStrengthSensor(MilonEntity, SensorEntity):
    """Latest strength measurement on one machine/exercise.

    The API names no unit. The value is in kilograms, like the weights of the
    training sets, but already as kg and not in grams.
    """

    _attr_translation_key = "device_strength"
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: MilonCoordinator, strength_key: str) -> None:
        super().__init__(coordinator, f"strength_{strength_key}")
        self.strength_key = strength_key
        self._attr_translation_placeholders = {
            "device": coordinator.data.strength[strength_key].name
        }

    @property
    def native_value(self) -> Any:
        record = self.coordinator.data.strength.get(self.strength_key)
        return record.value if record else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        record = self.coordinator.data.strength.get(self.strength_key)
        if not record:
            return None
        attrs = {
            "device": record.device,
            "exercise": record.exercise,
            "measured": record.measured.isoformat() if record.measured else None,
        }
        if record.side:
            attrs["side"] = record.side
        return attrs
