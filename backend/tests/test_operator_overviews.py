import unittest
from unittest.mock import patch

from app.schemas.device_schemas import DeviceResponse
from app.services.device_overview_service import DeviceOverviewService


class OperatorCacheTest(unittest.TestCase):
    def test_batch_reads_inventory_once_without_polling_even_on_cache_miss(self):
        devices = [
            DeviceResponse(
                name=f"Inverter {i}", device_id=str(i), status="pending", brand="SMA",
                model="Sunny Tripower CORE1 STP 50-40 (50 kW)", protocol="modbus_tcp",
                transport="tcp", connection_settings={"host": "192.0.2.1", "port": 502,
                                                       "unit_id": i+3}, created_at="2026-01-01",
            ) for i in range(48)
        ]
        root = "app.services.device_overview_service."
        with (
            patch(root+"device_service.list_devices", return_value=devices) as inventory,
            patch(root+"device_command_state_service.fleet_command_states", return_value={}) as states,
            patch(root+"live_cache.get", return_value=None),
            patch(root+"poll_device_with_runtime") as poll,
        ):
            batch = DeviceOverviewService().cached_overviews()
        self.assertEqual(len(batch), 48)
        self.assertEqual(batch["2"].diagnostics.data_freshness, "missing")
        inventory.assert_called_once()
        states.assert_called_once()
        poll.assert_not_called()
