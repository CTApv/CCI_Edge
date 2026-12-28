import runpy
from contextlib import closing
import sqlite3
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app.api.routes_fleet_control import update_modbus_slave_config
from app.config import settings
from app.schemas.fleet_control_schemas import ModbusTcpSlaveConfigRequest
from app.services.modbus_tcp_slave_config_service import ModbusTcpSlaveConfigService


class DockerCciTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.db = self.directory / "pv_edge_manager.db"
        self.enterContext(patch.multiple(settings, database_path=self.db,
                                         slave_docker_managed=False, modbus_tcp_slave_port=15020))
        self.service = ModbusTcpSlaveConfigService()
        self.service.update_config(**dict(asdict(self.service.get_config()), host="10.56.69.1",
                                          port=10502, enabled=True, unit_id=7))

    def test_bridge_overrides_stale_sqlite_and_rejects_bad_endpoint(self):
        settings.slave_docker_managed = True
        settings.modbus_tcp_slave_port = 10502
        current = self.service.get_config()
        self.assertEqual((current.host, current.port, current.unit_id), ("0.0.0.0", 10502, 7))
        for change in (dict(host="10.56.69.1"), dict(port=15020)):
            payload = ModbusTcpSlaveConfigRequest(**dict(asdict(current), **change))
            with self.assertRaises(HTTPException) as error:
                update_modbus_slave_config(payload)
            self.assertEqual(error.exception.status_code, 409)
        settings.slave_docker_managed = False
        self.assertEqual(self.service.get_config().host, "10.56.69.1")

    def test_custom_target_and_disabled_slave_survive_restart(self):
        settings.slave_docker_managed = True
        settings.modbus_tcp_slave_port = 16000
        self.service.update_config(**dict(asdict(self.service.get_config()), enabled=False,
                                          host="10.56.69.1", port=10502))
        result = ModbusTcpSlaveConfigService().get_config()
        self.assertEqual((result.enabled, result.host, result.port), (False, "0.0.0.0", 16000))

    def test_deploy_migrates_only_legacy_pair_and_keeps_interface(self):
        helper = runpy.run_path(str(Path(__file__).resolve().parents[2] / "deployment/docker/cci_endpoint.py"))
        def plan(bind, port=15020):
            return helper["migration"]({
                "environment": {"PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_PORT": port,
                                "PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_BIND": bind},
                "volumes": [{"source": str(self.directory), "target": "/var/lib/pv-edge-manager"}],
            })
        self.assertEqual(plan("15020"), "10502")
        self.assertEqual(plan("10.56.69.100:15020"), "10.56.69.100:10502")
        self.assertEqual(plan("15021"), "")
        self.assertEqual(plan("10502", 10502), "")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE modbus_tcp_slave_config SET port = 15020")
        self.assertEqual(plan("15020"), "")

    def test_check_published_and_internal_ports_separately(self):
        verify = runpy.run_path(str(Path(__file__).resolve().parents[2] / "deployment/docker/cci_endpoint.py"))["verify"]
        status = dict(enabled=True, running=True, docker_managed=True, host="0.0.0.0",
                      port=15020, docker_bind="15021")
        ports = {"15020/tcp": [{"HostIp": "0.0.0.0", "HostPort": "15021"}]}
        verify(status, ports)
        for changes in (dict(running=False), dict(host="10.56.69.1"), dict(port=10502),
                        dict(docker_bind="10502"), dict(docker_bind="10.56.69.100:15021")):
            with self.assertRaises(ValueError):
                verify(dict(status, **changes), ports)
        verify(dict(status, enabled=False, running=False), ports)
