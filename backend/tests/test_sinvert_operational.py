import struct
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.catalog.sinvert_s7_catalog import OPERATIONAL_MODEL, build_sinvert_s7_models
from app.services.sinvert_native_service import SinvertNativeService
from app.services.sinvert_operational_service import write_operational_reference
from app.services.inverter_io_service import inverter_io_service
from test_sinvert_native_service import Plc, Channel, REFERENCE


class SinvertOperationalTests(unittest.TestCase):
    def setUp(self):
        self.plc = Plc()
        self.plc.mk[55] = 1
        self.channel = Channel(self.plc)
        self.device = SimpleNamespace(
            device_id="operational-test", brand="SINVERT", protocol="s7_tcp",
            model=OPERATIONAL_MODEL, connection_settings={
                "host": "192.0.2.77", "port": 102, "rack": 0, "slot": 2,
                "sinvert_write_mode": "operational",
                "sinvert_nominal_power_kw": 2000, "sinvert_reference_max_kw": 2200,
            })
        self.service = SinvertNativeService(
            client_factory=lambda: self.plc, channel_factory=lambda *args: self.channel,
            device_getter=lambda _: self.device, audit=Mock(), reference=REFERENCE)
        self.service.interval = .03
        self.service.lease_seconds = .01
        self.addCleanup(self.service.stop_all)
        self.bench = patch("app.services.sinvert_bench_service.sinvert_bench_service.status",
                           return_value={"active": False})
        self.bench.start()
        self.addCleanup(self.bench.stop)
        self.native = patch("app.services.sinvert_operational_service.sinvert_native_service", self.service)
        self.native.start()
        self.addCleanup(self.native.stop)
        self.points = {p.key: p for p in build_sinvert_s7_models()[2].command_points}

    def test_explicit_activation_keeps_sending_after_commissioning_lease(self):
        status = self.service.start(self.device, 900, bench=False)
        self.assertTrue(status["continuous"])
        time.sleep(.12)
        self.assertTrue(self.service.status(self.device)["active"])
        self.assertGreater(len(self.channel.frames), 1)
        self.assertEqual(struct.unpack(">f", self.channel.frames[-1][32:36])[0], 900)

    def test_percent_command_uses_normal_io_entrypoint_and_nominal_container_power(self):
        self.service.start(self.device, 900, bench=False)
        result = inverter_io_service.write_command(self.device, self.points["active_power_limit"], 25)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.diagnostics["reference_kw"], 500)
        self.assertEqual(struct.unpack(">f", self.channel.frames[-1][32:36])[0], 500)
        self.assertFalse(result.diagnostics["physical_execution_confirmed"])

    def test_restart_requires_explicit_activation_and_rejects_stale_command(self):
        result = write_operational_reference(self.device, self.points["active_power_limit"], 25)
        self.assertFalse(result.success)
        self.assertFalse(result.diagnostics["write_attempted"])
        self.assertEqual(self.channel.frames, [])

    def test_zero_reference_survives_plc_shutdown_sequence_and_idle_units(self):
        self.service.start(self.device, 0, bench=False)
        self.plc.mk[55] = 0
        self.plc.mk[34] = 2
        self.plc.dbs[64][26] = 1
        time.sleep(.12)
        self.assertTrue(self.service.status(self.device)["active"])
        self.assertEqual(struct.unpack(">f", self.channel.frames[-1][32:36])[0], 0)

    def test_loss_of_remote_stops_channel_and_does_not_reconnect(self):
        self.service.start(self.device, 900, bench=False)
        self.plc.dbs[3][0] = 0
        deadline = time.monotonic() + 2
        while self.service.status(self.device)["active"] and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertFalse(self.service.status(self.device)["active"])
        result = write_operational_reference(self.device, self.points["active_power_limit"], 25)
        self.assertFalse(result.success)
        self.assertTrue(self.channel.closed)

    def test_limits_and_cpu_only_mode_are_checked_before_writes(self):
        with self.assertRaises(ValueError):
            self.service.start(self.device, 900, bench=True)
        self.device.connection_settings["sinvert_reference_max_kw"] = 0
        with self.assertRaises(ValueError):
            self.service.start(self.device, 900, bench=False)
        self.assertEqual(self.plc.writes, [])

    def test_kw_command_checks_maximum_and_readonly_preflight(self):
        self.service.interval = 100
        self.service.start(self.device, 900, bench=False)
        count = len(self.channel.frames)
        result = write_operational_reference(self.device, self.points["active_power_limit_kw"], 1000, dry_run=True)
        self.assertTrue(result.success)
        self.assertEqual(len(self.channel.frames), count)
        result = write_operational_reference(self.device, self.points["active_power_limit_kw"], 2300)
        self.assertFalse(result.success)
