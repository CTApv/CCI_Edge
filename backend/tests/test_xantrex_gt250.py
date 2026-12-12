"""GT250 gateway warm-up and command isolation, including inherited FC16 checks."""
from unittest.mock import patch
from app.services.fleet_dispatch_service import FleetDispatchService
from pymodbus.exceptions import ModbusIOException

import test_xantrex_gt500
from app.catalog.xantrex_gt500_catalog import GT250_E_MODELS, GT500_FIELD_FIRMWARE, GT250_SUPPORTED_FIRMWARE
from app.services.inverter_io_service import inverter_io_service


class XantrexGt250Tests(test_xantrex_gt500.XantrexGt500ControlTests):
    def setUp(self):
        super().setUp()
        self.gateway = next(m for m in self.models if m.model in GT250_E_MODELS)
        self.device.model = self.gateway.model
        self.command = self.gateway.command_points[0]
        self.before[6:8] = GT250_SUPPORTED_FIRMWARE
        self.client.read_holding_registers.return_value = self.response()
        self.client.comm_params.timeout_connect = 5.0

    def test_warmup_then_valid_data_on_same_client(self):
        pending = self.response()
        pending.registers[:] = [1] + [0] * 33
        self.client.read_holding_registers.side_effect = [pending, pending, self.response()]
        with patch('app.services.xantrex_gt500_service.sleep') as wait:
            result = self.read()
        self.assertEqual(wait.call_count, 2)
        self.assertEqual(self.client.read_holding_registers.call_count, 3)
        self.assertEqual(result.values['active_power_kw'], 33)
        self.assertEqual(result.values['gateway_communication_status'], 0)
        self.client.write_registers.assert_not_called()

    def test_warmup_budget_rejects_zero_filled_power(self):
        self.client.read_holding_registers.return_value.registers[:] = [1] + [0] * 33
        with patch('app.services.xantrex_gt500_service.sleep') as wait:
            with self.assertRaisesRegex(RuntimeError, 'stato 1'):
                self.read()
        self.assertEqual(wait.call_count, 8)
        self.assertEqual(self.client.read_holding_registers.call_count, 9)

    def test_preflight_recovers_from_first_timeout_and_reconnects_once(self):
        self.client.read_holding_registers.side_effect = [
            ModbusIOException('timeout'), ModbusIOException('timeout'),
            self.response(), self.response(2),
        ]
        result = self.write(2)
        self.assertTrue(result.success)
        self.assertEqual(result.diagnostics['transient_read_errors'], 2)
        self.client.close.assert_called_once()
        self.client.write_registers.assert_called_once_with(31, [2], device_id=1)
        self.assertEqual(self.client.comm_params.timeout_connect, 5.0)

    def test_timeout_during_warmup_and_readback(self):
        pending = self.response()
        pending.registers[:] = [1] + [0] * 33
        self.client.read_holding_registers.side_effect = [
            pending, ModbusIOException('timeout'), self.response(),
            ModbusIOException('timeout'), self.response(2),
        ]
        result = self.write(2)
        self.assertTrue(result.diagnostics['readback_confirmed'])
        self.client.close.assert_not_called()
        self.client.write_registers.assert_called_once()

    def test_lost_ack_reconciles_using_reads_only(self):
        self.client.write_registers.side_effect = ModbusIOException('lost ACK')
        self.client.read_holding_registers.side_effect = [self.response(), self.response(2)]
        result = self.write(2)
        self.assertTrue(result.success)
        self.assertFalse(result.diagnostics['write_accepted'])
        self.assertTrue(result.diagnostics['readback_confirmed'])
        self.client.write_registers.assert_called_once()

    def test_preflight_budget_blocks_write(self):
        self.client.read_holding_registers.side_effect = ModbusIOException('timeout')
        with patch('app.services.xantrex_gt500_service.monotonic', side_effect=[0, 0, 0, 18]):
            result = self.write(2)
        self.assertIn('timeout', result.error)
        self.client.read_holding_registers.assert_called_once()
        self.client.write_registers.assert_not_called()

    def test_ack_without_matching_readback_is_uncertain_failure(self):
        clock = [0.0]
        with patch('app.services.xantrex_gt500_service.monotonic', side_effect=lambda: clock[0]), \
                patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                      side_effect=lambda *a, **kw: kw['operation'](self.client)), \
                patch('app.services.xantrex_gt500_service.sleep', side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            result = inverter_io_service.write_command(self.device, self.command, 2)
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_accepted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.assertIn('incerto', result.error)
        self.client.write_registers.assert_called_once()

    def test_failed_write_is_not_replayed(self):
        self.client.write_registers.side_effect = ConnectionError('lost ACK')
        self.client.read_holding_registers.side_effect = [self.response(), self.response(fault=53)]
        result = self.write(2)
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_attempted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.client.write_registers.assert_called_once()

    def test_wrong_ack_is_reconciled_without_replay(self):
        self.client.write_registers.return_value.address = 32
        self.client.read_holding_registers.side_effect = [self.response(), self.response(2)]
        result = self.write(2)
        self.assertTrue(result.diagnostics['readback_confirmed'])
        self.assertFalse(result.diagnostics['write_accepted'])
        self.client.write_registers.assert_called_once()

    def test_fleet_keeps_uncertain_write_pending_even_if_device_goes_offline(self):
        service = FleetDispatchService()
        self.device.device_id = 'gt250'
        self.device.name = 'GT250'
        self.device.status = 'online'
        target = service._resolve_target(self.device, 10)
        args = dict(device=self.device, resolved_target=target, desired_percent=10,
                    desired_updated_at='2026-12-12T10:00:00+00:00', desired_source='cci',
                    desired_source_priority=400)
        with patch.object(service, '_endpoint_backoff_note', return_value=None), \
                patch('app.services.fleet_dispatch_service.command_service.send_active_power_limit_value') as send:
            send.return_value.success = False
            send.return_value.command = 'active_power_limit'
            send.return_value.diagnostics = {'stage': 'readback', 'error': 'Esito scrittura incerto: timeout'}
            previous, _ = service._reconcile_device(previous_state=None, **args)
            for status in ('offline', 'online'):
                self.device.status = status
                previous, _ = service._reconcile_device(previous_state=previous, **args)
                self.assertEqual(previous.control_state, 'pending')
                self.assertFalse(previous.telemetry_confirmed)
            send.assert_called_once()

    def test_disabled_gt250_is_not_fleet_eligible(self):
        self.device.connection_settings['xantrex_pvgt_control_enabled'] = False
        target = FleetDispatchService()._resolve_target(self.device, 50)
        self.assertEqual(target.eligibility, 'ineligible')

    def test_link_error_is_not_treated_as_warmup(self):
        self.client.read_holding_registers.return_value.registers[0] = 4
        with patch('app.services.xantrex_gt500_service.sleep') as wait:
            with self.assertRaisesRegex(RuntimeError, 'stato 4'):
                self.read()
        wait.assert_not_called()
        self.client.read_holding_registers.assert_called_once()

    def test_gt500_firmware_cannot_authorize_gt250_write(self):
        self.client.read_holding_registers.return_value.registers[6:8] = GT500_FIELD_FIRMWARE
        self.assertFalse(self.write().success)
        self.client.write_registers.assert_not_called()

    def test_initial_warmup_before_write_and_delayed_readback(self):
        pending = self.response()
        pending.registers[:] = [1] + [0] * 33
        self.client.read_holding_registers.side_effect = [pending, self.response(), self.response(), self.response(2)]
        result = self.write(2)
        self.assertTrue(result.success)
        self.assertTrue(result.diagnostics['readback_confirmed'])
        self.assertFalse(result.diagnostics['physical_execution_confirmed'])
        self.client.write_registers.assert_called_once_with(31, [2], device_id=1)

    def test_firmware_change_after_ack_is_not_confirmed(self):
        after = self.response(2)
        after.registers[6:8] = GT500_FIELD_FIRMWARE
        self.client.read_holding_registers.side_effect = [self.response(), after]
        result = self.write(2)
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_accepted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.client.write_registers.assert_called_once()

    def test_fast_poll_retries_warmup_and_includes_readback(self):
        pending = self.response()
        pending.registers[0] = 1
        self.client.read_holding_registers.side_effect = [pending, self.response()]
        with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                   side_effect=lambda *a, **kw: kw['operation'](self.client)), patch('app.services.xantrex_gt500_service.sleep'):
            result = inverter_io_service.read_active_power_only(self.device, self.gateway)
        self.assertEqual(result.values['active_power_limit'], 100)
        self.assertEqual(result.values['fault_code'], 0)

    def test_catalog_requires_explicit_control_opt_in(self):
        self.assertIs(self.gateway.defaults['xantrex_pvgt_control_enabled'], False)
        self.assertFalse(self.gateway.catalog_meta['field_tested'])
        self.assertEqual(self.gateway.catalog_meta['scope'], 'pvgt_gt250_mppt_control')
