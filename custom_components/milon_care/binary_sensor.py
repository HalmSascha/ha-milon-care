"""Binary sensor: is the account paired with a studio?"""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MilonConfigEntry
from .entity import MilonEntity
from .parser import studio_name


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MilonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([MilonStudioPaired(entry.runtime_data, "studio_paired")])


class MilonStudioPaired(MilonEntity, BinarySensorEntity):
    _attr_translation_key = "studio_paired"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.studios)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        names = [n for n in (studio_name(s) for s in self.coordinator.data.studios) if n]
        return {
            "studios": names,
            "records": self.coordinator.data.record_count,
        }
