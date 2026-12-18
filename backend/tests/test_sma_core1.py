import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.catalog.sma_core1_catalog import build_core1
from app.services import inverter_io_service as io


class CoreTest(unittest.TestCase):
    def read(self, words, unit=3):
        model = build_core1()
        self.assertFalse(model.command_points)
        client = Mock()
        reply = client.read_holding_registers.return_value
        reply.isError.return_value = False
        reply.registers = words
        device = SimpleNamespace(connection_settings=dict(host="test", unit_id=unit))
        with patch.object(io, "reserve"), patch.object(
                io.connection_manager, "execute_modbus_tcp",
                side_effect=lambda **kw: kw["operation"](client)):
            read = io.InverterIoService()._read_telemetry_points
            result = read(device, model, model.telemetry_points)
        client.read_holding_registers.assert_called_once_with(30775, count=8, device_id=3)
        return list(result.values.values())

    def test_scale(self):
        self.assertEqual(self.read([0, 50000, 65535, 64536, 32768, 0, 0, 0]),
                         [50, -1, None, 0])

    def test_invalid(self):
        for words in ([0], [32768, 0] * 4):
            with self.assertRaises(RuntimeError):
                self.read(words)
        with self.assertRaises(ValueError):
            self.read([], 126)

    def test_other_variant(self):
        fn = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                                "deployment/docker/check-core1.py"))["check"]
        client = Mock()
        reply = client.read_holding_registers.return_value
        reply.isError.return_value = False
        reply.registers = [0, 9339]
        with self.assertRaises(ValueError):
            fn(client, 3)
        client.read_holding_registers.assert_called_once_with(30053, count=2, device_id=3)

class CoreIdentityTest(unittest.TestCase):
    def setUp(self):
        from app.services import core1_identity as identity
        from app.schemas.device_schemas import DeviceResponse
        from app.services.device_service import DeviceService
        from datetime import datetime, UTC
        from threading import RLock
        self.identity = identity
        self.device = DeviceResponse(
            device_id="core1-id", created_at=datetime.now(UTC).isoformat(), status="pending",
            name="Tetto", brand="SMA", model=build_core1().model,
            protocol="modbus_tcp", transport="tcp",
            connection_settings={"host":"192.0.2.31", "port":502, "unit_id":126,
                                 "poll_interval_seconds":15})
        self.service = DeviceService.__new__(DeviceService)
        self.service._lock = RLock()
        self.service._devices = [self.device]
        self.service._persist_device = Mock()
        self.client = Mock()
        self.reply = self.client.read_holding_registers.return_value
        self.reply.isError.return_value = False
        self.reply.registers = [0, 9338]
        self.enterContext(patch.dict(identity._next, {}, clear=True))
        self.enterContext(patch.object(identity.connection_manager, "execute_modbus_tcp",
            side_effect=lambda **kw: kw["operation"](self.client)))
        self.sleep = self.enterContext(patch.object(identity, "sleep"))

    def test_existing_repair_and_heartbeat(self):
        fixed = self.service.repair_core1(self.device)
        self.client.read_holding_registers.assert_called_once_with(30053, count=2, device_id=3)
        self.service._persist_device.assert_called_once_with(fixed)
        self.assertEqual(fixed.device_id, self.device.device_id)
        self.assertEqual(fixed.connection_settings, dict(self.device.connection_settings, unit_id=3))
        self.assertEqual(self.device.connection_settings["unit_id"],126)
        self.assertIs(self.identity.normalize_core1(fixed), fixed)
        self.reply.registers = [0,14484,0,5000,0,5000,0,4484]
        result = io.InverterIoService().read_heartbeat(fixed,build_core1())
        self.assertAlmostEqual(result.values["active_power_kw"],14.484)
        self.sleep.assert_called_once()
        self.assertGreater(self.sleep.call_args.args[0],9)

    def test_wrong_short_or_timeout_preserves_config(self):
        for words in ([0,9339], [0], [0,9340], []):
            self.identity._next.clear()
            self.reply.registers = words
            with self.assertRaises(ValueError):
                self.service.repair_core1(self.device)
        self.identity._next.clear()
        self.client.read_holding_registers.side_effect = TimeoutError()
        with self.assertRaises(ValueError):
            self.service.repair_core1(self.device)
        self.service._persist_device.assert_not_called()

    def test_reject_duplicate_and_concurrent_edit(self):
        other = self.device.model_copy(update={"device_id":"other","connection_settings":
                                  dict(self.device.connection_settings, unit_id=3)})
        self.service._devices.append(other)
        with self.assertRaises(ValueError):
            self.service.repair_core1(self.device)
        self.service._devices = [self.device.model_copy(update={"name":"edited"})]
        with self.assertRaises(ValueError):
            self.service.repair_core1(self.device)
        self.service._persist_device.assert_not_called()

    def test_save(self):
        from app.schemas.device_schemas import DeviceCreate
        self.service._devices.clear()
        data = DeviceCreate(**self.device.model_dump(exclude={"device_id","status","created_at"}))
        with patch("app.services.fleet_dispatch_service.fleet_dispatch_service.request_dispatch"):
            created = self.service.create_device(data)
        self.assertEqual(created.connection_settings["unit_id"],3)
        self.assertEqual(data.connection_settings["unit_id"],126)

    def test_browse(self):
        from app.services.protocol_test_service import ProtocolTestService
        service = ProtocolTestService()
        def probe():
            return service._core1_probe(self.client, "192.0.2.31",502,126)
        for label in (b"STP 60-10",b"STP50-US-40",b"STP 50-40"):
            raw=b"SMA".ljust(32,b"\0")+label.ljust(32,b"\0")
            self.reply.registers = [21365,28243,1,66]+[
                int.from_bytes(raw[i:i+2],"big") for i in range(0,64,2)]+[0]*34
            result = probe()
            if label == b"STP 50-40":
                self.assertEqual(result.candidate_profiles[0].model, build_core1().model)
                self.assertEqual(result.unit_id,126)
            else:
                self.assertIsNone(result)
