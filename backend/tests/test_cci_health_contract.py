"""Regression contract for the passive CCI status consumed by Control Room."""
import unittest
from unittest.mock import patch

from app.api.routes_system import get_system_health, router
from app.services.cci_monitor import Monitor
from app.services.cci_profile import Config


class CciHealthContractTests(unittest.TestCase):
    def test_monitor_status_in_system_health(self):
        self.assertTrue(any(
            route.path == "/api/system/health" and "GET" in route.methods
            and route.endpoint is get_system_health for route in router.routes
        ))
        monitor = Monitor()

        def check(state, quality):
            with self.subTest(state=state, quality=quality):
                payload = get_system_health().model_dump(mode="json")["cci_monitor"]
                self.assertIsInstance(payload, dict)
                expected = {
                    "state": state, "quality": quality,
                    "enabled": monitor.config.enabled, "running": False,
                    "valid_at": monitor.valid_at, "latency_ms": monitor.latency,
                    "errors": monitor.errors, "error": monitor.error,
                    "storage_error": monitor.storage_error,
                    "device_id": monitor.source, "name": monitor.config.name,
                    "profile": "CCI-1",
                }
                for key, value in expected.items():
                    self.assertIs(type(payload[key]), type(value), key)
                    self.assertEqual(payload[key], value, key)
                self.assertTrue({"values", "alarms"}.isdisjoint(payload))

        with patch("app.services.system_health_service.monitor", monitor), patch(
            "app.services.system_health_service.device_service.list_devices", return_value=[]
        ):
            check("unconfigured", "missing")
            monitor.reset(Config(ip="192.0.2.1"))
            check("disabled", "missing")
            monitor.reset(Config(ip="192.0.2.1", enabled=True))
            check("pending", "missing")
            values = {"d2": False, "d3": True, "d4": True, "d5": True, "d6": True}
            for power, quality in [(53.0, "good"), (None, "partial")]:
                monitor.update(dict(values=dict(values, r1=power), error=None, latency_ms=7.5))
                check("online", quality)
            monitor.update(dict(error="timeout", latency_ms=2000.0))
            check("stale", "stale")
            monitor.failed_since -= monitor.config.tolerance + 1
            check("offline", "stale")
