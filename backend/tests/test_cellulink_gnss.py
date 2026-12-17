import hashlib
import json
import time
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from app.services import cellulink_gnss as cell
from app.services.gps_bridge import GPSBridge, GPSConfig

SAMPLE = dict(gnssStatus=True, gnssMode="3D", gnssDate="2026-02-14", gnssTime="11:00:00.000",
              gnssLatitude=dict(decimalDegrees=42.5, hemisphere="N"),
              gnssLongitude=dict(decimalDegrees=12.25, hemisphere="W"))
NOW = datetime(2026, 2, 14, 11, 0, 3, tzinfo=timezone.utc)


class CellulinkTests(unittest.TestCase):
    def test_position(self):
        for mode in ("2D", "3D"):
            self.assertEqual(cell.coordinates(dict(SAMPLE, gnssMode=mode), 120, NOW), "42.5, -12.25")
        for change in (dict(gnssStatus=False), dict(gnssMode="NoFix"), dict(gnssTime="10:00:00"),
                       dict(gnssLongitude=dict(decimalDegrees=181, hemisphere="E")),
                       dict(gnssLatitude=dict(decimalDegrees=True, hemisphere="N"))):
            with self.assertRaises(cell.RouterError):
                cell.coordinates({**SAMPLE, **change}, 120, NOW)

    def test_default_and_operator_switch(self):
        bridge = GPSBridge()
        self.assertEqual(GPSConfig().source, "gpsd")
        bridge.config = GPSConfig(source="cellulink")
        with patch.object(cell, "read_position", return_value=(200, "42.5, -12.25")) as read:
            self.assertEqual(bridge.acquire(), (200, "42.5, -12.25"))
            self.assertEqual(read.call_args.args[0], bridge.config.ip)
            self.assertNotIn("password", str(bridge.snapshot()))
            bridge.config = GPSConfig(source="cellulink", enabled=False)
            self.assertEqual(bridge.acquire()[0], 409)
            read.assert_called_once()

    @patch.object(cell.http.client, "HTTPSConnection")
    def test_reject_certificate_before_sending(self, factory):
        conn = factory.return_value
        conn.sock = None
        def connect():
            conn.sock = Mock()
            conn.sock.getpeercert.return_value = b"unexpected"
        conn.connect.side_effect = connect
        with self.assertRaises(cell.RouterError):
            cell.fetch("10.0.0.2", "operator", "example", "0"*64, time.monotonic()+3)
        conn.request.assert_not_called()
        conn.close.assert_called_once()

    @patch.object(cell, "_auth_retry_after", 0)
    @patch.object(cell.secrets, "token_urlsafe", side_effect=["state", "verifier"])
    @patch.object(cell.http.client, "HTTPSConnection")
    def test_flow(self, factory, nonce):
        conn = factory.return_value
        conn.sock = None
        def connect():
            conn.sock = Mock()
            conn.sock.getpeercert.return_value = b"test"
        conn.connect.side_effect = connect

        def response(data, location=None):
            r = Mock(status=302 if location else 200)
            r.getheader.return_value = location
            r.read.return_value = json.dumps(data).encode()
            return r
        conn.getresponse.side_effect = [
            response({}, "/pxc_auth/?state=router"),
            response({}, "/wbm/oauth_callback?state=state&code=test"),
            response({"access_token": "test"}), response(SAMPLE)]
        result = cell.fetch("10.0.0.2", "operator", "example",
                            hashlib.sha256(b"test").hexdigest(), time.monotonic()+4)
        self.assertEqual(result, SAMPLE)
        self.assertEqual(conn.request.call_args.args[:2], ("GET", "/api/v1/gnss"))
        self.assertEqual(conn.request.call_args.args[3]["Authorization"], "Bearer test")
