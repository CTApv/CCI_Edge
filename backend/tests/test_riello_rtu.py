import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
from app.services import riello_rtu as driver
from app.services.inverter_io_service import inverter_io_service as io
from app.services.fleet_dispatch_service import FleetDispatchService
from app.services.riello_power import dispatch
from app.schemas.device_schemas import DeviceUpdate


class RielloSerialTests(unittest.TestCase):
    def setUp(self):
        self.model = driver.build_riello_rtu()
        self.device = DeviceUpdate(brand=self.model.brand, model=self.model.model,
            name="test", status="online", transport="serial", protocol="modbus_rtu",
            connection_settings=dict(self.model.defaults, port="/dev/ttyUSB0", riello_serial="TEST"))
        self.point = self.model.command_points[0]
        self.client = Mock()
        self.data = {0x1A10: b"TEST".ljust(16, bytes(1)), 0x1A00: b"SIRIO-ES 100".ljust(16, bytes(1)),
                     0x1037: (130000).to_bytes(4, "big"), driver.LIMIT: bytes([0, 10])}
        def read(address, count, device_id):
            raw = self.data.get(address, bytes(2*count))
            return SimpleNamespace(dev_id=device_id, isError=lambda: False,
                registers=[int.from_bytes(raw[i:i+2], "big") for i in range(0, len(raw), 2)])
        self.client.read_holding_registers.side_effect = read
        self.client.write_register.return_value = SimpleNamespace(dev_id=1, function_code=6,
            address=driver.LIMIT, registers=[10], isError=lambda: False)
        manager = patch.object(driver.connection_manager, "execute_modbus_rtu",
                               side_effect=lambda **kw: kw["operation"](self.client))
        manager.start()
        self.addCleanup(manager.stop)

    def test_telemetry_and_dispatch(self):
        values = io.read_telemetry(self.device, self.model).values
        self.assertEqual(values["active_power_kw"], 13)
        self.assertEqual(values["active_power_limit"], 10)
        self.assertEqual(dispatch(None, [self.device], {}, {}, None, None), {})
        self.assertIsNone(io.build_command_broadcast_signature(self.device, self.point, 10))
        self.assertEqual(FleetDispatchService()._resolve_target(self.device, 10).eligibility, "eligible")

    def test_addressed_write_and_readback(self):
        result = io.write_command(self.device, self.point, 10)
        self.assertTrue(result.success, result.error)
        self.client.write_register.assert_called_once_with(0x3005, 10, device_id=1)
        self.assertTrue(result.diagnostics["readback_confirmed"])
        self.assertFalse(result.diagnostics["physical_execution_confirmed"])
        self.data[driver.LIMIT] = bytes([0, 100])
        self.assertFalse(io.write_command(self.device, self.point, 10).success)

    def test_wrong_serial_and_invalid_limit(self):
        for value in [-1, 101, float("nan")]:
            self.assertFalse(io.write_command(self.device, self.point, value).success)
        self.device.connection_settings["riello_serial"] = "OTHER"
        self.assertFalse(io.write_command(self.device, self.point, 10).success)
        self.client.write_register.assert_not_called()
