import unittest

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

    def test_read_only_probes(self):
        models = build_csi_nidec()
        self.assertEqual(len(models), 7)
        for model in models:
            normalize_connection_settings(protocol=model.protocol, transport=model.transport,
                                          settings=model.defaults, require_required_settings=True)
            self.assertFalse(model.command_points)
            self.assertFalse(model.catalog_meta["field_tested"])
            points = model.telemetry_points
            self.assertEqual(len(points), len({p.key for p in points}))
            self.assertEqual(model.defaults["test_register"], points[0].address)
            self.assertEqual(model.defaults["test_function"], points[0].register_type)
            self.assertEqual(model.defaults["test_count"], points[0].length)

    def test_wire_examples(self):
        single, first, second, solar, v1, a130, a160 = build_csi_nidec()
        self.assertEqual(solar.defaults["stop_bits"], 2)
        self.assertEqual(a130.defaults["baud_rate"], 19200)
        self.assertEqual(a160.transport, "tcp")
        for model, address, words, expected in [
            (single, 3077, [1, 0], 65.536), (first, 0x8106, [65526], -1),
            (second, 0x8015, [1, 2], 65538), (solar, 325, [2, 1], 65538),
            (solar, 411, [26214], 100), (v1, 1926, [450], 45),
            (a130, 1819, [45], 45), (a160, 16012, [68], 68),
        ]:
            point = next(p for p in model.telemetry_points if p.address == address)
            value = InverterIoService()._decode_register_value(
                registers=words, start_address=address, point=point)
            self.assertAlmostEqual(value * point.scale, expected)
        for model in (v1, a130, a160):
            self.assertFalse(any("summary_metric" in p.protocol_meta for p in model.telemetry_points))
