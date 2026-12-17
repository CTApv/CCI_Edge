import json
from datetime import datetime, timezone
import socket
import socketserver
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from app.services import gps_bridge as gps
from app.config import settings
from app.api import routes_gps
from app.database import get_connection
from fastapi import HTTPException

FIX = b'{"class":"TPV","mode":3,"lat":36.847002333,"lon":14.501458167}\r\n'


class Antenna(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        watch = b""
        while not watch.endswith(b"\n"):
            part = self.request.recv(100)
            if not part:
                return
            watch += part
        self.server.requests.append(watch)
        try:
            self.server.stream(self.request)
        except OSError:
            pass


class SettingsTests(unittest.TestCase):
    def test_validation(self):
        for bad in (dict(ip="localhost"), dict(ip="127.0.0.1"), dict(ip="169.254.169.254"),
                    dict(port=0), dict(port=65536)):
            with self.assertRaises(ValueError):
                gps.GPSConfig(**bad)

    def test_legacy_config_and_restart(self):
        with TemporaryDirectory() as tmp, patch.object(settings, "database_path", Path(tmp)/"edge.db"):
            bridge = gps.GPSBridge()
            bridge.initialize()
            self.assertTrue(bridge.config.enabled)
            legacy = dict(ip="192.168.10.2", port=3123, enabled=False, control_room="100.120.132.33")
            with get_connection() as db:
                db.execute("INSERT INTO gps_config VALUES(1,?)", (json.dumps(legacy),))
            bridge.initialize()
            legacy.pop("control_room")
            self.assertEqual(bridge.snapshot()["config"], {**legacy, "source": "gpsd"})
            self.assertEqual(bridge.acquire()[0], 409)
            bridge.update(gps.GPSConfig(**dict(legacy, enabled=True)))
            new = gps.GPSBridge()
            new.initialize()
            with patch.object(gps, "read_fix", return_value="1, 2") as read:
                self.assertEqual(new.acquire(), (200, "1, 2"))
                self.assertEqual(read.call_args.args[0], ("192.168.10.2", 3123))

    def test_position_contract(self):
        with patch.object(routes_gps.gps_bridge, "acquire", return_value=(200, "0, -123.125")):
            result = routes_gps.gps_position()
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["latitude"], 0.0)
            self.assertEqual(result["longitude"], -123.125)
            self.assertTrue(result["timestamp"].endswith("Z"))
            datetime.fromisoformat(result["timestamp"])
            self.assertEqual(routes_gps.gps_test(), {"latitude": "0", "longitude": "-123.125"})

    def test_errors_without_coordinates(self):
        for status in (409, 503, 504):
            with patch.object(routes_gps.gps_bridge, "acquire", return_value=(status, "failed")):
                with self.assertRaises(HTTPException) as exc:
                    routes_gps.gps_position()
                self.assertEqual(exc.exception.status_code, status)
                self.assertEqual(exc.exception.headers["Cache-Control"], "no-store")


class Tests(unittest.TestCase):
    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        self.source = self.start(socketserver.ThreadingTCPServer(("127.0.0.1", 0), Antenna))
        self.source.daemon_threads = True
        self.source.requests = []
        self.source.stream = lambda conn: conn.sendall(FIX)
        self.address = self.source.server_address
        self.lock = threading.Lock()

    def get(self):
        return gps.position(self.address, self.lock)

    def test_fragmented_first_fix_closes_immediately(self):
        closed = threading.Event()

        def stream(conn):
            conn.sendall(b'bad\n{"class":"VERSION"}\n{"class":"TPV","mode":1}\n' + FIX[:12])
            time.sleep(.05)
            conn.sendall(FIX[12:] + b'{"class":"TPV","lat":0,"lon":0}\n')
            if not conn.recv(1):
                closed.set()

        self.source.stream = stream
        self.assertEqual(self.get(), (200, "36.847002333, 14.501458167"))
        self.assertTrue(closed.wait(1))
        self.source.stream = lambda conn: conn.sendall(b'{"class":"TPV","lat":-90,"lon":180}\n')
        self.assertEqual(self.get(), (200, "-90, 180"))
        self.assertEqual(self.source.requests, [b'?WATCH={"enable":true,"json":true,"nmea":true};\n'] * 2)

    @staticmethod
    def sentence(body):
        checksum = 0
        for c in body.encode():
            checksum ^= c
        return f"${body}*{checksum:02X}\r\n".encode()

    def test_nmea_live_fragment_and_recovery(self):
        stamp = datetime.now(timezone.utc)
        valid = self.sentence(f"GNRMC,{stamp:%H%M%S}.00,A,4230.000,S,01115.000,W,0,0,{stamp:%d%m%y},,,A")
        def stream(conn):
            conn.sendall(valid.replace(b"4230", b"4130") + valid[:15])
            time.sleep(.02)
            conn.sendall(valid[15:])
        self.source.stream = stream
        self.assertEqual(self.get(), (200, "-42.5, -11.25"))

    def test_nmea_checksum_quality_date_and_midnight(self):
        now = datetime(2026, 12, 16, 0, 0, 12, tzinfo=timezone.utc)
        gga = "GPGGA,235956,4100.000,N,01530.000,E,1,09,1,10,M,1,M,,"
        rmc = "GNRMC,000004,A,4100.000,N,01530.000,E,0,0,161226,,,A"
        for text in (gga, rmc):
            self.assertEqual(gps.coordinates(self.sentence(text), now=now), "41.0, 15.5")
        for text in (gga.replace(",1,09", ",0,09"), gga.replace("235956", "231000"),
                     gga.replace("4100", "4160"), gga.replace("01530", "18001"),
                     rmc.replace("161226", "151226"), rmc.replace(",A,", ",V,"),
                     rmc.replace(",N,", ",W,"), rmc[:-1]+"N", "GNRMC,000000"):
            self.assertIsNone(gps.coordinates(self.sentence(text), now=now), text)
        self.assertIsNone(gps.coordinates(b"$"+gga.encode(), now=now))
        for stamp in ("2026-12-15T21:00:00Z", "invalid", None):
            data = dict(json.loads(FIX), time=stamp)
            self.assertIsNone(gps.coordinates(json.dumps(data).encode(), now=now))

    def test_refused_and_timeout_are_distinct(self):
        with patch.object(gps.socket, "socket") as factory:
            conn = factory.return_value.__enter__.return_value
            conn.connect.side_effect = ConnectionRefusedError()
            self.assertIn("rifiutata", self.get()[1])
            conn.connect.side_effect = TimeoutError()
            self.assertIn("scaduta", self.get()[1])

    def test_invalid_fixes(self):
        for line in (b'null', b'[]', b'\xff', b'{"class":"SKY","lat":1,"lon":2}',
                     b'{"class":"TPV","lat":NaN,"lon":0}', b'{"class":"TPV","lat":1,"lon":181}',
                     b'{"class":"TPV","lat":true,"lon":1}', b'{"class":"TPV","lat":"2","lon":1}',
                     b'{"class":"TPV","lat":1,"lon":2,"mode":1}'):
            self.assertIsNone(gps.coordinates(line))

    def test_total_deadline_even_with_continuous_data(self):
        def stream(conn):
            while True:
                conn.sendall(b'{"class":"TPV","mode":1}\n')
                time.sleep(.06)

        self.source.stream = stream
        start = time.monotonic()
        self.assertEqual(self.get()[0], 504)
        elapsed = time.monotonic() - start
        print("No fix: %.3f s" % elapsed)
        self.assertTrue(4.7 <= elapsed <= 5.0)

    def test_idle_socket_and_recovery(self):
        self.source.stream = lambda conn: conn.recv(1)
        start = time.monotonic()
        self.assertEqual(self.get()[0], 504)
        elapsed = time.monotonic() - start
        print("Idle: %.3f s" % elapsed)
        self.assertTrue(1.9 <= elapsed < 3)
        self.source.stream = lambda conn: conn.sendall(FIX)
        self.assertEqual(self.get()[0], 200)

    def test_limits_and_disconnect(self):
        self.source.stream = lambda conn: None
        self.assertEqual(self.get()[0], 504)
        self.source.stream = lambda conn: conn.sendall(b"x" * 70000)
        self.assertEqual(self.get()[0], 504)
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            self.address = unused.getsockname()
            self.assertEqual(self.get()[0], 504)

    def test_connection_budget(self):
        with patch.object(gps.socket, "socket") as factory:
            conn = factory.return_value.__enter__.return_value
            conn.connect.side_effect = socket.timeout
            self.assertEqual(gps.position(gps.ANTENNA, threading.Lock())[0], 504)
            conn.settimeout.assert_called_once_with(3.0)

    def test_busy_antenna_does_not_open_a_second_socket(self):
        with patch.object(gps, "BUDGET", .15), self.lock:
            self.assertEqual(self.get()[0], 504)
            self.assertFalse(self.source.requests)

    def test_concurrent_requests(self):
        started = threading.Event()
        release = threading.Event()

        def stream(conn):
            started.set()
            release.wait(1)
            conn.sendall(FIX)

        self.source.stream = stream
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.get)
            self.assertTrue(started.wait(1))
            second = pool.submit(self.get)
            time.sleep(.15)
            self.assertEqual(len(self.source.requests), 1)
            release.set()
            self.assertEqual([first.result()[0], second.result()[0]], [200, 200])
        self.assertEqual(len(self.source.requests), 2)


if __name__ == "__main__":
    unittest.main()
