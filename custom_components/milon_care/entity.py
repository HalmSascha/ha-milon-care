"""Base entity for milon care."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MilonCoordinator


class MilonEntity(CoordinatorEntity[MilonCoordinator]):
    """Common device info: one service device per milon account."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MilonCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.auid}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.auid))},
            name="milon",
            manufacturer="milon industries (unofficial)",
            model="milonME NEXT account",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://github.com/HalmSascha/ha-milon-care",
        )
