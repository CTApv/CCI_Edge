from datetime import datetime
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from app.services import riello_service as rs


class RielloTests(unittest.TestCase):
    def test_shared_logger_and_serial(self):
        stamp = datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d %H:%M:%S")
        html = "".join(f"<tr><td><a>{i}</a></td><td>SIRIO-ES 100</td><td>S{i}</td>"
                       f"<td>12250</td><td>32</td><td>{stamp}</td><td>RS485-1</td></tr>"
                       for i in range(1, 10))
        with patch.object(rs, "_cache", {}), patch.object(rs, "fetch", return_value=rs.parse_table(html)) as fetch:
            for i in range(1, 10):
                config = dict(host="test", unit_id=i, riello_serial=f"S{i}")
                self.assertEqual(rs.read(config)["active_power_kw"], 12.25)
            fetch.assert_called_once()
            with self.assertRaises(ValueError):
                rs.read(dict(config, riello_serial="other"))
            with self.assertRaises(ValueError):
                rs.parse_table(html + html)
            fetch.return_value[9][5] = "2021-01-01 10:00:00"
            with self.assertRaises(ValueError):
                rs.read(config)
