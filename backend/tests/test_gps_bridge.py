import http.client
import socket
import socketserver
import os
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from app.services import gps_bridge as gps
from app.config import settings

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


class LifecycleTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_backend_lifecycle(self):
        bridge = gps.GPSBridge()
        bridge.config = gps.GPSConfig()
        with patch.object(gps, "Bridge") as factory:
            bridge.start()
            factory.assert_not_called()
            os.environ["PV_EDGE_MANAGER_GPS_IP"] = "100.100.100.10"
            bridge.start()
            bridge.start()
            factory.assert_called_once_with(("0.0.0.0", 5000), "100.120.132.11")
            bridge.stop()
            bridge.stop()
            factory.return_value.shutdown.assert_called_once()
            factory.return_value.server_close.assert_called_once()

    @patch.dict(os.environ, {"PV_EDGE_MANAGER_GPS_IP": "0.0.0.0"}, clear=True)
    def test_invalid_bind_does_not_start_listener(self):
        with patch.object(gps, "Bridge") as factory, self.assertLogs(gps.logger, "ERROR"):
            bridge = gps.GPSBridge()
            bridge.config = gps.GPSConfig()
            bridge.start()
            factory.assert_not_called()


class SettingsTests(unittest.TestCase):
    @patch.dict(os.environ, {"PV_EDGE_MANAGER_GPS_IP": "100.119.142.49"}, clear=True)
    def test_validation(self):
        for bad in (dict(ip="localhost"), dict(ip="127.0.0.1"), dict(ip="169.254.169.254"),
                    dict(port=0), dict(port=65536), dict(control_room="10.0.0.1"),
                    dict(control_room="100.119.142.49")):
            with self.assertRaises(ValueError):
                gps.GPSConfig(**bad)

    @patch.dict(os.environ, {}, clear=True)
    def test_settings_survive_restart_and_test_uses_saved_address(self):
        with TemporaryDirectory() as tmp, patch.object(settings, "database_path", Path(tmp)/"edge.db"):
            bridge = gps.GPSBridge()
            bridge.initialize()
            self.assertTrue(bridge.config.enabled)
            self.assertFalse(bridge.snapshot()["running"])
            bridge.update(gps.GPSConfig(enabled=False))
            with self.assertRaises(RuntimeError):
                bridge.test()
            cfg = gps.GPSConfig(ip="192.168.10.2", port=3123, control_room="100.120.132.33")
            bridge.update(cfg)
            new = gps.GPSBridge()
            new.initialize()
            self.assertEqual(new.config, cfg)
            with patch.object(gps, "read_fix", return_value="1, 2") as read:
                self.assertEqual(new.test(), (200, "1, 2"))
                self.assertEqual(read.call_args.args[0], (cfg.ip, cfg.port))

    @patch.dict(os.environ, {"PV_EDGE_MANAGER_GPS_IP": "100.119.142.49"}, clear=True)
    def test_switch_updates_access_and_disables_listener(self):
        with TemporaryDirectory() as tmp, patch.object(settings, "database_path", Path(tmp)/"edge.db"), patch.object(gps, "Bridge") as factory:
            bridge = gps.GPSBridge()
            bridge.initialize()
            self.assertIs(factory.return_value.gps_lock, bridge.gps_lock)
            bridge.update(gps.GPSConfig(control_room="100.120.132.33"))
            self.assertEqual(factory.call_args.args[1], "100.120.132.33")
            self.assertFalse(bridge.update(gps.GPSConfig(enabled=False))["running"])
            self.assertEqual(factory.return_value.server_close.call_count, 2)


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
        self.http = self.start(gps.Bridge(("127.0.0.1", 0), "127.0.0.1",
                                          self.source.server_address))

    def get(self, path="/posizione"):
        client = http.client.HTTPConnection(*self.http.server_address, timeout=7)
        try:
            client.request("GET", path)
            response = client.getresponse()
            self.assertEqual(response.getheader("Content-Type"), "text/plain; charset=utf-8")
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return response.status, response.read().decode()
        finally:
            client.close()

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
        self.assertEqual(self.source.requests, [b'?WATCH={"enable":true,"json":true}\n'] * 2)

    def test_invalid_fixes(self):
        for line in (b'null', b'[]', b'\xff', b'{"class":"SKY","lat":1,"lon":2}',
                     b'{"class":"TPV","lat":NaN,"lon":0}', b'{"class":"TPV","lat":1,"lon":181}',
                     b'{"class":"TPV","lat":true,"lon":1}', b'{"class":"TPV","lat":"2","lon":1}',
                     b'{"class":"TPV","lat":1,"lon":2,"mode":1}'):
            self.assertIsNone(gps.coordinates(line))

    def test_restricted_access(self):
        self.assertEqual(self.get("/other")[0], 404)
        self.http.control_room = "100.120.132.11"
        with self.assertRaises((OSError, http.client.RemoteDisconnected)):
            self.get()
        self.assertFalse(self.source.requests)
        for ip in ("0.0.0.0", "127.0.0.1", "10.0.0.1", "100.128.0.1"):
            with self.assertRaises(ValueError):
                gps.tailnet_ip(ip)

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
            self.http.antenna = unused.getsockname()
            self.assertEqual(self.get()[0], 504)

    def test_connection_budget(self):
        with patch.object(gps.socket, "socket") as factory:
            conn = factory.return_value.__enter__.return_value
            conn.connect.side_effect = socket.timeout
            self.assertEqual(gps.position(gps.ANTENNA, threading.Lock())[0], 504)
            conn.settimeout.assert_called_once_with(3.0)

    def test_busy_antenna_does_not_open_a_second_socket(self):
        with patch.object(gps, "BUDGET", .15), self.http.gps_lock:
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
