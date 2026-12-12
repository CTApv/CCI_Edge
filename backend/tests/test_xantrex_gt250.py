"""GT250 gateway warm-up and command isolation, including inherited FC16 checks."""
from unittest.mock import patch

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
        self.assertEqual(wait.call_count, 4)
        self.assertEqual(self.client.read_holding_registers.call_count, 5)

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
