import smtplib
import unittest
from datetime import datetime, timedelta, UTC
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from fastapi import HTTPException
from app.config import settings
from app.database import get_connection
from app.api import routes_notifications as routes
from app.services import notification_rules as rules
from app.services import notification_center as nc
from app.services.notification_store import initialize, preferences, save, Journal, period_bounds

NOW = datetime(2026, 12, 1, 15, tzinfo=UTC)
RULE = "inverter.offline"


class TestNotifications(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(settings, "database_path", Path(temp.name) / "app.db"))
        self.enterContext(patch.object(nc.system_identity_service, "get_snapshot", return_value={"edge_id": "test"}))
        initialize()
        self.worker = nc.NotificationCenter()
        self.worker.journal = Journal("test")
        self.cfg = rules.Preferences(enabled=True, mail_enabled=True, sender="pv@example.com",
                                     recipients=["ops@example.com"], host="smtp.example.com",
                                     username="pv", delay_s=0, rules=[RULE])
        save(self.cfg, 0, "test-secret", False, NOW)

    def evaluate(self, active, seconds=0, devices=("inv1",)):
        with get_connection() as db:
            row, cfg = preferences(db)
            points = [rules.Condition(RULE, key, key, active) for key in devices]
            self.worker.journal.evaluate(db, row, cfg, points, NOW + timedelta(seconds=seconds))

    def rows(self, table):
        with get_connection() as db:
            return db.execute("SELECT * FROM " + table + " ORDER BY rowid").fetchall()

    def test_debounce_restart_no_false_recovery(self):
        save(self.cfg.model_copy(update={"delay_s": 30}), 1, "", False, NOW)
        for t, active in enumerate([True, None, True, True, True]):
            self.evaluate(active, t * 10)
        self.assertFalse(self.rows("nc_events"))
        self.evaluate(True, 50)
        initialize()
        self.worker.journal = Journal("test")
        self.evaluate(None, 60)
        self.evaluate(True, 70)
        self.evaluate(False, 80)
        events = self.rows("nc_events")
        self.assertEqual(["activated", "cleared"], [e["transition"] for e in events])
        self.assertEqual(events[0]["episode"], events[1]["episode"])
        self.assertNotEqual(events[0]["event_id"], events[1]["event_id"])

    def test_rule_removed_is_not_recovery(self):
        self.evaluate(True)
        save(self.cfg.model_copy(update={"rules": []}), 1, "", False, NOW)
        self.evaluate(False)
        self.assertEqual(self.rows("nc_events")[-1]["transition"], "interrupted")
        self.assertEqual([x["state"] for x in self.rows("nc_delivery")], ["cancelled"])

    def test_aggregate_and_send(self):
        self.evaluate(True, devices=("a", "b"))
        self.assertIsNone(self.worker.claim(NOW))
        with patch.object(nc, "send_message", return_value=("sent", None)) as send:
            with patch.object(nc, "datetime", wraps=datetime) as clock:
                clock.now.return_value = NOW + timedelta(minutes=1)
                self.worker.deliver()
                self.worker.deliver()
            send.assert_called_once()
            self.assertEqual(len(send.call_args.args[3]), 2)
        self.assertEqual([x["state"] for x in self.rows("nc_delivery")], ["sent"]*2)

    def test_uncertain_after_crash(self):
        self.evaluate(True)
        self.worker.claim(NOW + timedelta(minutes=1))
        initialize()
        self.assertEqual(self.rows("nc_delivery")[0]["state"], "uncertain")
        self.assertIsNone(self.worker.claim(NOW + timedelta(days=1)))

    def test_retry_limit(self):
        self.evaluate(True)
        with patch.object(nc, "datetime", wraps=datetime) as clock, patch.object(
                nc, "send_message", side_effect=smtplib.SMTPDataError(451, b"private")) as send:
            for i in range(1, 5):
                clock.now.return_value = NOW + timedelta(hours=i)
                self.worker.deliver()
            self.assertEqual(send.call_count, 3)
        row = self.rows("nc_delivery")[0]
        self.assertEqual((row["state"], row["error"]), ("failed", "smtp_rejected"))

    def test_starttls_and_unknown_acceptance(self):
        self.evaluate(True)
        args = self.worker.claim(NOW + timedelta(minutes=1))
        with patch.object(nc.smtplib, "SMTP") as smtp:
            client = smtp.return_value
            client.send_message.side_effect = smtplib.SMTPServerDisconnected()
            self.assertEqual(nc.send_message(*args, "Test")[0], "uncertain")
            client.starttls.assert_called_once()
            client.login.assert_called_once_with("pv", "test-secret")
            client.close.assert_called_once()

    def test_reports_deduplicated(self):
        cfg = self.cfg.model_copy(update={"reports": ["daily", "weekly", "monthly"]})
        save(cfg, 1, "", False, NOW)
        self.evaluate(True)
        self.evaluate(False, 86400)
        self.evaluate(False, 86401)
        reports = [r for r in self.rows("nc_events") if r["transition"] == "report"]
        self.assertEqual(len(reports), 1)
        self.assertIn("attivazioni 1", reports[0]["content"])
        self.assertEqual(str(period_bounds("monthly", NOW, 8)[0]), "2026-11-01")
        self.assertEqual(str(period_bounds("weekly", NOW, 8)[0]), "2026-11-23")

    def test_direct_access_with_legacy_owner(self):
        with get_connection() as db:
            db.execute("UPDATE nc_settings SET owner='legacy:hash'")
        initialize()
        with patch.object(routes.device_service, "list_devices", return_value=[]):
            public = routes.configuration()
            self.assertTrue(public["has_password"])
            self.assertNotIn("legacy:hash", str(public))
            self.assertNotIn("test-secret", str(public))
            public["config"]["delay_s"] = 90
            updated = routes.update(public)
            self.assertTrue(updated["has_password"])
            self.assertEqual(updated["revision"], 2)
        self.assertEqual({route.path for route in routes.router.routes},
                         {"/api/notifications/" + path for path in ("config", "status", "test")})
        with self.assertRaises(HTTPException) as exc:
            routes.check(NS(headers={"sec-fetch-site": "cross-site"}), NS(headers={}))
        self.assertEqual(exc.exception.status_code, 403)

    def test_saved_secret_and_test_limit(self):
        row = self.rows("nc_settings")[0]
        self.assertNotIn("test-secret", str(dict(row)))
        with self.assertRaises(ValueError):
            save(self.cfg.model_copy(update={"host": "other.example.com"}), 1, "", False, NOW)
        with self.assertRaises(ValueError):
            save(self.cfg, 0, "", False, NOW)
        self.worker.test(1)
        with self.assertRaises(ValueError):
            self.worker.test(1)

    def test_sleep_requires_no_production(self):
        cfg = rules.Preferences(sleep_devices=["a"])
        devices = [NS(name=k, device_id=k, status=s) for k,s in [("a","offline"),("b","online")]]
        with patch.object(rules.device_service, "list_devices", return_value=devices), \
             patch.object(rules, "fleet_setpoint_service"), patch.object(rules, "live_cache") as cache:
            cache.get.return_value.telemetry = []
            metrics = cache.get.return_value.metrics
            metrics.physical_measurements_available = True
            for power, expected in [(0, None), (3, True)]:
                metrics.power_kw = power
                item = next(o for o in rules.observe(cfg, NOW.replace(hour=21)) if o.rule == RULE)
                self.assertIs(item.active, expected)

    def test_cci_validation_and_stale(self):
        with self.assertRaises(ValueError):
            rules.Preferences(rules=["cci.d2"])
        cfg = rules.Preferences(rules=["cci.d2","plant.mismatch"], validated_source="a",
                                validated=["cci.d2","plant.mismatch"])
        cci = dict(name="CCI", enabled=True, state="online", device_id="a", quality="good",
                   values={"d2": False, "r33": 80}, valid_at=NOW.isoformat())
        target = NS(updated_source="modbus_tcp_slave", active_power_limit_percent=50)
        def values():
            return [o.active for o in rules.cci_conditions(cfg, cci, target, NOW) if o.rule in cfg.rules]
        self.assertEqual(values(), [True, True])
        cci["state"] = "stale"
        self.assertEqual(values(), [None, None])
        cci["device_id"] = "b"
        self.assertEqual(values(), [])
