import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services.active_power_limit_resolver import active_power_limit_resolver
from app.services.active_power_limit_readback_resolver import active_power_limit_readback_resolver

from app.core.connection_settings import normalize_connection_settings

from app.api.routes_catalog import list_catalog_models
from app.catalog.csi_nidec import build_csi_nidec
from app.services.inverter_io_service import InverterIoService


class CatalogFamiliesTest(unittest.TestCase):
    def test_api_classification(self):
        rows = list_catalog_models()
        for row in rows:
            self.assertTrue(row["family"] and row["family"] != "Altri modelli", row["model"])
        families = {r["model"]: r["family"] for r in rows}
        self.assertNotEqual(families["SUN2000-2KTL-L0"], families["SUN2000-2KTL-L1"])
        self.assertEqual(families["CSI-3PH 1A"], families["CSI-3PH 1B"])

    def test_probes(self):
        models = build_csi_nidec()
        self.assertEqual(len(models), 7)
        for model in models:
            normalize_connection_settings(protocol=model.protocol, transport=model.transport,
                                          settings=model.defaults, require_required_settings=True)
            self.assertFalse(any(p.key.startswith("raw_") for p in model.telemetry_points))
            self.assertFalse(model.catalog_meta["field_tested"])
            points = model.telemetry_points
            self.assertEqual(len(points), len({p.key for p in points}))
            self.assertEqual(model.defaults["test_register"], points[0].address)
            self.assertEqual(model.defaults["test_function"], points[0].register_type)
            self.assertEqual(model.defaults["test_count"], points[0].length)

    def test_wire_examples(self):
        single, first, second, solar, v1, a130, remote = build_csi_nidec()
        self.assertEqual(solar.defaults["stop_bits"], 2)
        self.assertEqual(a130.defaults["baud_rate"], 19200)
        self.assertEqual(v1.transport, "tcp")
        for model, address, words, expected in [
            (single, 3077, [1, 0], 65.536), (first, 0x8106, [65526], -1),
            (second, 0x8015, [1, 2], 65538), (solar, 325, [2, 1], 65538),
            (solar, 411, [26214], 100), (v1, 1926, [450], 45),
            (a130, 1819, [45], 45), (remote, 0x0708, [680], 68),
        ]:
            point = next(p for p in model.telemetry_points if p.address == address)
            value = InverterIoService()._decode_register_value(
                registers=words, start_address=address, point=point)
            self.assertAlmostEqual(value * point.scale, expected)
        for model in (v1, a130):
            self.assertFalse(any("summary_metric" in p.protocol_meta for p in model.telemetry_points))

    def test_addressed_cci_writes_and_feedback(self):
        single, first, second, solar, v1, a130, remote = build_csi_nidec()
        for model in (single, first, second):
            self.assertIsNone(active_power_limit_resolver.resolve_for_write(model, 50))
        io = InverterIoService()
        for model, address, echo, words in [
            (solar, 11, 411, [0, 13107, 26214, 8742]),
            (v1, 1926, 1926, [0, 500, 1000, 334]),
            (a130, 1819, 1819, [0, 50, 100, 33]),
            (remote, 0x0708, 0x0708, [0, 500, 1000, 334]),
        ]:
            device = SimpleNamespace(brand=model.brand, model=model.model, protocol=model.protocol,
                                     transport=model.transport, connection_settings=model.defaults)
            client = Mock()
            client.write_register.return_value.isError.return_value = False
            mode = client.read_holding_registers.return_value
            mode.isError.return_value = False
            mode.registers = [1]
            feedback = active_power_limit_readback_resolver.resolve_point(model).telemetry_point
            self.assertEqual(feedback.address, echo)
            essential = io._select_essential_readable_points(model.telemetry_points)
            self.assertIn(feedback, essential)
            if model is remote:
                self.assertIn("power_mode", [p.key for p in essential])
            with patch("app.services.inverter_io_service.connection_manager.execute_" + model.protocol,
                       side_effect=lambda **kw: kw["operation"](client)):
                for percent, word in zip([0, 50, 100, 33.35], words):
                    resolved = active_power_limit_resolver.resolve_for_write(model, percent)
                    command = resolved.command_point
                    self.assertIsNone(io.build_command_broadcast_signature(device, command, percent))
                    result = io.write_command(device, command, resolved.requested_value)
                    self.assertTrue(result.success, result)
                    self.assertEqual(client.write_register.call_args.args, (address, word))
                    self.assertEqual(client.write_register.call_args.kwargs["device_id"],
                                     255 if model is v1 else 1)
                    for raw, expected in [(word, True), (65535, False)]:
                        telemetry = [SimpleNamespace(key=feedback.key, value=raw * feedback.scale,
                                                     unit="%", quality="valid"),
                                     SimpleNamespace(key="power_mode", value=1, quality="valid")]
                        confirmation = active_power_limit_readback_resolver.evaluate(
                            inverter_model=model, telemetry=telemetry, desired_percent=percent,
                            resolved_value=percent, resolved_unit="%", resolved_max_value=100)
                        self.assertEqual(confirmation.confirmed, expected, (model.model, percent, raw))
                for invalid in (-1, 101, float("nan")):
                    self.assertFalse(io.write_command(device, command, invalid).success)
                if model is remote:
                    mode.registers = [0]
                    with self.assertRaises(ValueError):
                        io.write_command(device, command, 40)
                self.assertEqual(client.write_register.call_count, 4)
