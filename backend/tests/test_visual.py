import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from app.api import routes_visual as routes


class VisualTest(unittest.TestCase):
    def test_aggregate_path_precedes_device_lookup(self):
        from app.main import app
        schema = list(app.openapi()["paths"])
        self.assertLess(schema.index("/api/devices/cached-overviews"), schema.index("/api/devices/{device_id}"))

    def test_isolation(self):
        with patch.dict(os.environ, PV_VISUAL_TOKEN="a" * 36, PV_SCADA_TOKEN="b" * 36):
            for router, check, valid, wrong in [
                (routes.visual, routes.visual_access, "a", "b"),
                (routes.scada, routes.scada_access, "b", "a"),
            ]:
                for route in router.routes:
                    self.assertEqual(route.methods, {"GET"})
                    self.assertIn(check, [d.call for d in route.dependant.dependencies])
                check("Bearer " + valid * 36)
                for header in (None, "Bearer " + wrong * 36):
                    with self.assertRaises(HTTPException) as exc:
                        check(header)
                    self.assertEqual(exc.exception.status_code, 401)
            os.environ["PV_VISUAL_TOKEN"] = ""
            with self.assertRaises(HTTPException) as exc:
                routes.visual_access("Bearer ")
            self.assertEqual(exc.exception.status_code, 503)

    def test_stale_not_zero(self):
        tag = SimpleNamespace(key="power", value=0, unit="kW", quality="valid")
        diag = SimpleNamespace(communication_state="online", data_freshness="fresh", last_valid_data_at=None)
        o = SimpleNamespace(device=SimpleNamespace(name="A"), diagnostics=diag, telemetry=[tag])
        with patch.object(routes, "cached_overviews", return_value={"abc": o}):
            def get():
                return routes.single("abc")["devices"][0]["tags"]["power"]
            self.assertEqual(get()["value"], 0)
            diag.data_freshness = "stale"
            self.assertIsNone(get()["value"])
            diag.data_freshness = "fresh"
            diag.communication_state = "offline"
            self.assertEqual(get()["quality"], "unavailable")
            with self.assertRaises(HTTPException) as exc:
                routes.single("absent")
            self.assertEqual(exc.exception.status_code, 404)

    def test_cache_only(self):
        with patch("app.services.device_overview_service.poll_device_with_runtime",
                   side_effect=AssertionError("field I/O")):
            for endpoint in (routes.inventory, routes.plant, routes.control, routes.alarms, routes.live, routes.tags):
                endpoint()
            routes.history(max_points=60)
            snapshot = routes.registers()
            self.assertEqual(len(snapshot["holding"]), 16)
            self.assertGreater(len(snapshot["inputs"]), 248)
