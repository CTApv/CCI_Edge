"""Exercise real SQLite audit writes; mocked audit calls hide nested writer locks."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.config import settings
from app.services.fleet_setpoint_service import FleetSetpointService
from app.services.runtime_event_service import RuntimeEventService

class FleetSourceAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original = settings.database_path
        settings.database_path = Path(self.temp.name) / 'fleet.db'
        self.events = RuntimeEventService()
        self.audit_patch = patch('app.services.fleet_setpoint_service.runtime_event_service', self.events)
        self.config_patch = patch('app.services.fleet_setpoint_service.modbus_tcp_slave_config_service.get_config', return_value=SimpleNamespace(cci_enabled=True))
        self.audit_patch.start(); self.config_patch.start()
        self.service = FleetSetpointService()
    def tearDown(self):
        self.config_patch.stop(); self.audit_patch.stop()
        settings.database_path = self.original
        self.temp.cleanup()
    def test_clear_cci_target_commits_rejection_and_audit(self):
        self.service.set_active_power_limit_percent(100, source='modbus_tcp_slave')
        state = self.service.clear_active_power_limit_percent(source='api')
        self.assertEqual(state.active_power_limit_percent,100)
        self.assertEqual(state.updated_source,'modbus_tcp_slave')
        self.assertEqual(state.last_rejected_source,'api')
        self.assertIn('priorita inferiore',state.last_rejected_reason)
        warnings = [e for e in self.events.list_recent_events() if e.title == 'Override setpoint ignorato']
        self.assertEqual(len(warnings),1)
        self.assertEqual(warnings[0].message,state.last_rejected_reason)
    def test_manual_override_rejection_also_records_audit(self):
        self.service.set_active_power_limit_percent(80,source='modbus_tcp_slave')
        state=self.service.set_active_power_limit_percent(20,source='api')
        self.assertEqual(state.active_power_limit_percent,80)
        self.assertTrue(any(e.level=='warning' for e in self.events.list_recent_events()))
    def test_manual_target_clear_still_succeeds(self):
        self.service.set_active_power_limit_percent(80,source='api')
        state=self.service.clear_active_power_limit_percent(source='api')
        self.assertIsNone(state.active_power_limit_percent)
        self.assertIsNone(state.last_rejected_reason)
