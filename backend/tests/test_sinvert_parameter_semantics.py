import unittest
from dataclasses import replace

from app.catalog.sinvert_s7_catalog import build_sinvert_s7_models
from app.services.sinvert_s7_service import SinvertS7Service


class RegulatorParameterTests(unittest.TestCase):
    def test_corrected_word_aligned_parameter_offsets_are_read_only(self):
        points = {point.key: point for point in build_sinvert_s7_models()[0].telemetry_points}
        for key, offset in (("controller_q_range", 48), ("controller_p_range", 52),
                            ("controller_p_gradient", 66), ("controller_fallback_a", 70)):
            point = points[key]
            self.assertEqual(point.address, offset)
            self.assertFalse(point.writable)
            self.assertEqual(SinvertS7Service._spec(point)[1:4], (579, offset, 4))
        self.assertEqual(points["controller_fallback_a"].unit, "kW/container")

    def test_parameter_override_cannot_change_verified_address_or_unit(self):
        point = next(point for point in build_sinvert_s7_models()[0].telemetry_points
                     if point.key == "controller_p_range")
        for changed in (replace(point, address=48), replace(point, unit="%")):
            with self.assertRaises(ValueError):
                SinvertS7Service._spec(changed)
