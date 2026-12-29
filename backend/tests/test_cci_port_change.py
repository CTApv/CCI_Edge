import importlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.api import routes_cci_port as api


class CciPortChangeTests(unittest.TestCase):
    def setUp(self):
        path = str(Path(__file__).resolve().parents[2] / "deployment/docker")
        with patch.object(sys, "path", [path, *sys.path]):
            self.agent = importlib.import_module("cci_port_agent")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = self.root / "compose.env"
        self.state = self.root / "status.json"
        self.initial = b"OTHER=untouched\nPV_EDGE_MANAGER_MODBUS_TCP_SLAVE_PORT=15020\n"
        self.env.write_bytes(self.initial)
        self.enterContext(patch.multiple(self.agent, ENV=self.env, STATE=self.state))

    def test_api_unavailable_and_stale(self):
        with patch.object(api, "CONTROL", self.root / "missing"):
            self.assertEqual(api.port_status()["stage"], "unavailable")
        with self.assertRaises(ValidationError):
            api.Change(port="10502", key="abc", expected="15020")
        with patch.object(api.settings, "slave_docker_bind", "10502"):
            with self.assertRaises(HTTPException) as exc:
                api.change_port(api.Change(port=15500, key="abc", expected="15020"))
            self.assertEqual(exc.exception.status_code, 409)

    def test_only_port_and_bind_can_change(self):
        for bad in [True, 1, 80, 8000, 65536, "502\nIMAGE=bad"]:
            with self.assertRaises(ValueError):
                self.agent.updated(self.initial, "15020", bad)
        for ip in ("", "10.56.69.100:", "[::1]:"):
            result = self.agent.updated(self.initial, ip + "15020", 10502)
            self.assertIn(b"OTHER=untouched\n", result)
            self.assertIn(("SLAVE_BIND=" + ip + "10502").encode(), result)
            self.assertIn(b"SLAVE_PORT=10502", result)
            self.assertEqual(result, self.agent.updated(result, ip + "10502", 10502))

    def test_change_and_rollback(self):
        old = "127.0.0.1:15020"
        slave = dict(docker_bind=old, port=15020, enabled=True, running=True,
                     host="0.0.0.0", docker_managed=True)
        a = self.agent
        self.enterContext(patch.object(a, "config", return_value="url"))
        self.enterContext(patch.object(a, "inspect_slave", return_value=slave))
        self.enterContext(patch.object(a, "published", return_value={
            "15020/tcp": [{"HostIp": "127.0.0.1", "HostPort": "15020"}]}))
        self.enterContext(patch.object(a, "compose"))
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            target = busy.getsockname()[1]
            with self.assertRaises(OSError):
                a.change(target, old)
            self.assertEqual(self.env.read_bytes(), self.initial)
        with patch.object(a, "recreate", side_effect=[RuntimeError(), True]) as restart:
            a.change(target, old)
            self.assertEqual(json.loads(self.state.read_bytes())["stage"], "rollback")
            self.assertEqual(self.env.read_bytes(), self.initial)
            restart.assert_called_with("url", 15020, old)
        with patch.object(a, "recreate", return_value=True):
            a.change(target, old)
            self.assertEqual(json.loads(self.state.read_bytes())["stage"], "done")
            self.assertIn(f"SLAVE_PORT={target}", self.env.read_text())
            self.assertEqual((self.root / "compose.env.cci-backup").read_bytes(), self.initial)
