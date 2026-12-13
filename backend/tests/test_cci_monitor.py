import json
import struct
import tempfile
import unittest
from pathlib import Path
from socketserver import BaseRequestHandler, TCPServer
from threading import Thread
from time import monotonic
from unittest.mock import patch

from app.config import settings
from app.services.cci_profile import Config, decode
from app.services.cci_monitor import Monitor, read
from app.services.power_history_service import PowerHistoryService


class Slave(BaseRequestHandler):
    def handle(self):
        with self.request.makefile("rb") as stream:
            for _ in range(2):
                packet = stream.read(12)
                if not packet:
                    break
                tid, _, _, unit, fc, start, count = struct.unpack(">HHHBBHH", packet)
                self.server.calls.append((unit, fc, start, count))
                if fc == 4:
                    data = struct.pack(">H20f", 40, -123.25, *range(19))
                else:
                    data = bytes([0xfd, 2, 4])
                self.request.sendall(struct.pack(">HHHBBB", tid, 0, len(data)+3, unit, fc, len(data))+data)


class CciTests(unittest.TestCase):
    def test_wire(self):
        with TCPServer(("127.0.0.1", 0), Slave) as server:
            server.calls = []
            thread = Thread(target=server.handle_request, daemon=True)
            thread.start()
            result = read(Config(ip="127.0.0.1", port=server.server_address[1], unit=4, order="ABCD"))
            thread.join(2)
            self.assertIsNone(result["error"])
            self.assertEqual(server.calls, [(4, 4, 0, 41), (4, 2, 1, 19)])
            values = result["values"]
            self.assertEqual(values["r1"], -123.25)
            self.assertEqual(values["r39"], 18)
            self.assertTrue(values["d19"])
            self.assertFalse(values["d2"])
            self.assertNotIn("d8", values)

    def test_order_and_missing(self):
        for order in ["ABCD", "CDAB", "BADC", "DCBA"]:
            raw = struct.pack(">f", 50.25)
            pair = struct.unpack(">HH", bytes(raw["ABCD".index(i)] for i in order))
            values = decode([0, *pair] + [65535]*38, [True]*19, order)
            self.assertEqual(values["r1"], 50.25)
            self.assertIsNone(values["r3"])
        with self.assertRaises(ValueError):
            decode([], [], "ABCD")

    def test_loss_and_recovery(self):
        m = Monitor()
        m.reset(Config(ip="10.0.0.1", enabled=True, attempts=2))
        bits = [False]*19
        m.update(dict(error=None, latency_ms=3, values=decode([1]*41, bits, "ABCD")))
        with patch("app.services.cci_monitor.acquire", side_effect=TimeoutError) as mock:
            m.update(read(m.config))
            self.assertEqual(mock.call_count, 2)
        self.assertEqual(m.snapshot()["state"], "stale")
        m.failed_since = monotonic()-60
        self.assertEqual(m.snapshot()["state"], "offline")
        self.assertTrue(m.snapshot()["alarms"][0]["active"])
        m.update(dict(error=None, latency_ms=2, values=decode([1]*41, [True]*19, "ABCD")))
        self.assertTrue(m.snapshot()["alarms"][0]["cleared"])
        self.assertEqual(m.snapshot()["state"], "online")

    def test_storage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "database_path", Path(tmp)/"db"), patch.object(
            settings, "power_history_database_path", Path(tmp)/"history"
        ):
            m = Monitor()
            m.start()
            self.assertEqual(m.snapshot()["state"], "unconfigured")
            m.save(Config(ip="10.0.0.1"))
            m.stop()
            m.start()
            m.stop()
            self.assertEqual(m.snapshot()["state"], "disabled")
            history = PowerHistoryService()
            history.append_cci("now", "{}")
            self.assertEqual(history.cci_history(1)[0]["at"], "now")

    def test_field_order(self):
        # FC04 fixture at r27 from commissioning. Low word first.
        words = [70] + [0]*40
        words[27:29] = [8913, 16968]
        words[33:35] = [0, 17096]
        values = decode(words, [False]*19, Config().order)
        self.assertAlmostEqual(values["r27"], 50.034, places=3)
        self.assertEqual(values["r33"], 100)

    def test_restore_unresolved_condition(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "database_path", Path(tmp)/"db"), patch.object(
            settings, "power_history_database_path", Path(tmp)/"history"
        ):
            history = PowerHistoryService()
            cfg = Config(enabled=True, ip="10.0.0.1")
            with patch("app.services.cci_monitor.power_history_service", history), patch("app.services.cci_monitor.Thread"):
                m = Monitor()
                m.start()
                m.save(cfg)
                m.update(dict(error=None, latency_ms=3, values=decode([1]*41, [False]*19, "CDAB")))
                history.append_cci("now", json.dumps(m.snapshot()))
                restored = Monitor()
                restored.start()
                self.assertEqual(restored.snapshot()["state"], "stale")
                self.assertEqual(restored.snapshot()["alarms"][0]["quality"], "stale")
                restored.save(Config(ip="10.0.0.2"))
                self.assertFalse(restored.snapshot()["alarms"])
