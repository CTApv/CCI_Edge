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
        with patch.dict(io._core1_next, {}, clear=True), patch.object(
                io.connection_manager, "execute_modbus_tcp",
                side_effect=lambda **kw: kw["operation"](client)):
            read = io.InverterIoService()._read_telemetry_points
            result = read(device, model, model.telemetry_points)
            with self.assertRaises(RuntimeError):
                read(device, model, model.telemetry_points)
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
