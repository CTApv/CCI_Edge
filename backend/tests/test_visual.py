import os
import tempfile
from pathlib import Path
from app.services import visual_auth as auth
from fastapi import Response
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

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(auth, "password_path", return_value=Path(tmp.name)/"auth.json"))
        self.enterContext(patch.object(auth, "_sessions", {}))
        self.enterContext(patch.object(auth, "_attempts", auth.deque()))
        self.enterContext(patch.object(auth, "ITERATIONS", 1000))

    def signin(self, password="example-pass", new=None):
        credentials = auth.Credentials(username="root", password=password, new_password=new)
        return "Bearer " + auth.login(credentials, Response())["token"]

    def test_credentials(self):
        with self.assertRaises(HTTPException) as e:
            self.signin()
        self.assertEqual(e.exception.status_code, 503)
        auth.save_password("example-pass")
        old = self.signin()
        updated = self.signin(new="different-pass")
        self.assertNotIn("different-pass", auth.password_path().read_text())
        with self.assertRaises(HTTPException):
            self.signin()
        with self.assertRaises(HTTPException):
            auth.visual_access(old)
        auth.visual_access(updated)
        auth.logout(updated)
        with self.assertRaises(HTTPException):
            auth.visual_access(updated)

    def test_activity_not_polling(self):
        auth.save_password("example-pass")
        with patch.object(auth.time,"monotonic",return_value=1) as clock:
            first, second = self.signin(), self.signin()
            clock.return_value=1799
            auth.visual_access(first)
            auth.activity(second)
            clock.return_value=1801
            with self.assertRaises(HTTPException):
                auth.visual_access(first)
            auth.visual_access(second)

    def test_limit(self):
        auth.save_password("example-pass")
        for status in [401]*5+[429]:
            with self.assertRaises(HTTPException) as exc:
                self.signin("wrong")
            self.assertEqual(exc.exception.status_code, status)

    def test_isolation(self):
        with patch.dict(os.environ, PV_VISUAL_TOKEN="a" * 36, PV_SCADA_TOKEN="b" * 36):
            auth.save_password("example-pass")
            session = self.signin()
            for router, check, valid, wrong in [
                (routes.visual, routes.visual_access, "a", "b"),
                (routes.scada, routes.scada_access, "b", "a"),
            ]:
                for route in router.routes:
                    self.assertEqual(route.methods, {"GET"})
                    self.assertIn(check, [d.call for d in route.dependant.dependencies])
                check(session if router is routes.visual else "Bearer " + valid * 36)
                for header in (None, "Bearer " + wrong * 36):
                    with self.assertRaises(HTTPException) as exc:
                        check(header)
                    self.assertEqual(exc.exception.status_code, 401)
            with self.assertRaises(HTTPException):
                routes.visual_access("Bearer " + "a" * 36)
            os.environ["PV_SCADA_TOKEN"] = ""
            with self.assertRaises(HTTPException) as exc:
                routes.scada_access("Bearer ")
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
