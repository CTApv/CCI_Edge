import socket
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.services import riello_power as rp
from app.services.fleet_dispatch_service import FleetDispatchService
from app.schemas.device_schemas import DeviceResponse


class PowerTests(unittest.TestCase):
    def test_wire_echo(self):
        frames = []
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            sock.settimeout(4)
            def responder():
                with sock.accept()[0] as c:
                    c.settimeout(3)
                    frame = c.makefile("rb").read(12)
                    frames.append(frame)
                    c.sendall(frame)
            worker = Thread(target=responder)
            worker.start()
            rp.send("127.0.0.1", sock.getsockname()[1], 48, lambda: True)
            worker.join(4)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0][2:], bytes.fromhex("00000006000630050030"))

    def test_group_recovery(self):
        service = FleetDispatchService()
        devices = [DeviceResponse(device_id=str(i), name=str(i), created_at="", status="online",
            brand=rp.BRAND, model=rp.MODEL, protocol="modbus_tcp", transport="tcp",
            connection_settings=dict(host="192.0.2.1", port=502, unit_id=i, riello_group_size=9,
                                     riello_serial=str(i))) for i in range(1, 10)]
        state = SimpleNamespace(active_power_limit_percent=50, updated_at=service._utc_now(),
                                updated_source="modbus_tcp_slave", effective_source_priority=1000)
        targets = {d.device_id: service._resolve_target(d, 50) for d in devices}
        previous = {}
        def cycle():
            results = rp.dispatch(service, devices, targets, previous, state, lambda: state)
            previous.update({k: v[0] for k, v in results.items()})
            return previous["1"]
        with patch.object(rp.riello_service, "check_group"), patch.object(rp, "send") as send:
            send.side_effect = ConnectionRefusedError("offline")
            self.assertEqual(cycle().control_state, "error")
            cycle()
            send.assert_called_once()
            service._clear_command_retry_backoff("1")
            send.side_effect = None
            self.assertEqual(cycle().last_sent_percent, 50)
            cycle()
            self.assertEqual(send.call_count, 2)
            self.assertTrue(all(not c.telemetry_confirmed for c in previous.values()))
            self.assertEqual(len(previous), 9)
