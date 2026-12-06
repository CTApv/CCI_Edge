import unittest

from app.catalog.solaredge_catalog import build_solaredge_models
from app.services.inverter_io_service import inverter_io_service


class SolarEdgeCatalogTests(unittest.TestCase):
    def test_sunspec_scaling_and_read_only_contract(self):
        model = build_solaredge_models()[0]
        self.assertEqual(model.command_points, [])
        self.assertFalse(any(p.writable for p in model.telemetry_points))
        values = inverter_io_service._apply_point_scaling(model.telemetry_points, {
            "active_power_kw": 6412, "power_sf": 1,
            "total_energy_kwh": 324560000, "energy_sf": 0,
            "temperature_c": 4350, "temperature_sf": -2, "status": 4,
        })
        self.assertAlmostEqual(values["active_power_kw"], 64.12)
        self.assertAlmostEqual(values["total_energy_kwh"], 324560)
        self.assertAlmostEqual(values["temperature_c"], 43.5)
        self.assertEqual(values["status"], 4)

    def test_unavailable_values_do_not_become_measurements(self):
        model = build_solaredge_models()[0]
        values = inverter_io_service._apply_point_scaling(model.telemetry_points, {
            "active_power_kw": -32768, "power_sf": 0, "total_energy_kwh": 4294967295, "energy_sf": 0,
        })
        self.assertIsNone(values["active_power_kw"])
        self.assertIsNone(values["total_energy_kwh"])
