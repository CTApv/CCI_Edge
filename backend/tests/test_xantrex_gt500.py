from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app.api.routes_catalog import list_catalog_models
from app.catalog.xantrex_gt500_catalog import GT500_E_MODELS, GT250_E_MODELS, PVGT_MODELS, GT500_NATIVE_MODELS, build_xantrex_gt500_models
from app.catalog.xantrex_catalog import build_xantrex_gt_models
from app.schemas.protocol_schemas import ProtocolTestRequest
from app.services.active_power_limit_resolver import active_power_limit_resolver
from app.services.device_service import device_service
from app.services.inverter_io_service import inverter_io_service
from app.services.inverter_profile_resolver import inverter_profile_resolver
from app.services.protocol_test_service import ProtocolTestService
from app.services.xantrex_gt500_service import xantrex_gt500_service


class XantrexGt500Tests(unittest.TestCase):
    def setUp(self):
        self.models = build_xantrex_gt500_models('modbus_tcp', 'tcp')
        self.gateway = self.models[0]
        self.device = SimpleNamespace(brand='Xantrex', model=self.gateway.model, protocol='modbus_tcp', transport='tcp',
            connection_settings={'host': '127.0.0.1', 'port': 502, 'unit_id': 1}, profile_overrides={})
        self.client = Mock()
        self.client.read_holding_registers.return_value = SimpleNamespace(
            registers=[0, 4, 4, 0, 4, 3, 0x0710, 0x0C0D] + [0]*10 + [330, 12, 3, 582, 55, 355, 500] + [0]*6 + [100, 0, 0], isError=lambda: False)

    def read(self):
        with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                   side_effect=lambda *a, **kw: kw['operation'](self.client)):
            return inverter_io_service.read_telemetry(self.device, self.gateway)

    def test_mppt_default_only_for_new_standard_gt500_e(self):
        from app.schemas.device_schemas import DeviceCreate, DeviceUpdate

        key = "xantrex_pvgt_control_enabled"
        for profile in build_xantrex_gt500_models("modbus_tcp", "tcp"):
            if profile.model not in PVGT_MODELS:
                continue
            expected = profile.model == GT500_E_MODELS[0]
            self.assertIs(profile.defaults[key], expected)
            args = dict(name="INV", brand="Xantrex", model=profile.model,
                        protocol="modbus_tcp", transport="tcp")
            settings = {"host": "192.168.250.1", "port": 502, "unit_id": 1}
            created = DeviceCreate(**args, connection_settings=settings)
            self.assertIs(created.connection_settings.get(key, False), expected)
            disabled = DeviceCreate(**args, connection_settings={**settings, key: False})
            self.assertIs(disabled.connection_settings[key], False)
            updated = DeviceUpdate(**args, status="online", connection_settings=settings)
            self.assertFalse(updated.connection_settings.get(key, False))

    def test_all_eight_families_are_separate_from_legacy(self):
        models = build_xantrex_gt_models('modbus_tcp', 'tcp')
        self.assertEqual({m.model for m in models}, {'GT Series', *PVGT_MODELS, *GT500_NATIVE_MODELS})
        self.assertEqual(len(build_xantrex_gt500_models('modbus_rtu', 'serial')), 6)
        for model in self.models:
            if model.model in GT500_NATIVE_MODELS:
                self.assertFalse(model.command_points)
                self.assertIsNone(active_power_limit_resolver.resolve_for_write(model, 50))
                self.assertFalse(model.catalog_meta['field_tested'])
            else:
                self.assertIsNotNone(active_power_limit_resolver.resolve_for_write(model, 50))

    def test_diagnostics_are_passive_and_bounded(self):
        result = self.read()
        self.assertEqual(result.values['system_state'], 4)
        self.assertAlmostEqual(result.values['active_power_kw'], 33.0)
        self.client.read_holding_registers.assert_called_once_with(0, count=34, device_id=1)
        self.client.write_registers.assert_not_called()
        self.assertTrue(inverter_io_service.supports_active_power_fast_poll(self.gateway))

    def test_gateway_error_does_not_publish_stale_states(self):
        for status in [4, 1, 0xFFFF]:
            self.client.read_holding_registers.return_value.registers[0] = status
            with self.subTest(status=status), self.assertRaisesRegex(RuntimeError, 'non validi'):
                self.read()
        self.client.write_registers.assert_not_called()

    def test_short_response_is_rejected(self):
        self.client.read_holding_registers.return_value.registers = [0]
        with self.assertRaisesRegex(RuntimeError, 'incompleta'):
            self.read()

    def test_heartbeat_and_fast_poll_still_validate_gateway_health(self):
        for method in [inverter_io_service.read_heartbeat, inverter_io_service.read_active_power_only]:
            with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                       side_effect=lambda *a, **kw: kw['operation'](self.client)):
                self.assertEqual(method(self.device, self.gateway).values['gateway_communication_status'], 0)
                self.client.read_holding_registers.return_value.registers[0] = 4
                with self.assertRaisesRegex(RuntimeError, 'non validi'):
                    method(self.device, self.gateway)
                self.client.read_holding_registers.return_value.registers[0] = 0
        self.client.write_registers.assert_not_called()

    def test_native_families_cannot_be_provisioned(self):
        for model in GT500_NATIVE_MODELS:
            for protocol, transport in [('modbus_tcp', 'tcp'), ('modbus_rtu', 'serial'), ('modbus_rtu', 'tcp')]:
                with self.subTest(model=model, protocol=protocol, transport=transport):
                    with self.assertRaisesRegex(ValueError, 'non operativa'):
                        device_service._ensure_catalog_profile_exists(brand='Xantrex', model=model, protocol=protocol, transport=transport)

    def test_pending_connection_test_does_not_open_network(self):
        service = ProtocolTestService()
        with patch.object(service, '_test_profile_connection') as probe:
            result = service.test_connection(ProtocolTestRequest(brand='Xantrex', model=GT500_NATIVE_MODELS[0],
                protocol='modbus_tcp', transport='tcp', connection_settings={'host': '127.0.0.1'}))
        self.assertFalse(result.success)
        self.assertFalse(result.diagnostics['request_attempted'])
        probe.assert_not_called()

    def test_overrides_cannot_route_a_native_family_to_legacy_driver(self):
        self.device.model = GT500_NATIVE_MODELS[0]
        legacy = build_xantrex_gt_models('modbus_tcp', 'tcp')[0]
        with patch('app.services.inverter_io_service.xantrex_modbus_service.read_points') as legacy_read:
            with self.assertRaisesRegex(ValueError, 'non operativa'):
                inverter_io_service.read_telemetry(self.device, legacy)
        legacy_read.assert_not_called()

    def test_every_family_blocks_generic_commands_and_broadcast(self):
        command = build_xantrex_gt_models('modbus_tcp', 'tcp')[0].command_points[0]
        for name in (*PVGT_MODELS, *GT500_NATIVE_MODELS):
            self.device.model = name
            self.assertFalse(inverter_io_service.write_command(self.device, command, 0).success)
            self.assertIsNone(inverter_io_service.build_command_broadcast_signature(self.device, command, 0))
            self.assertFalse(inverter_io_service.write_command_broadcast(self.device, command, 0).success)

    def test_gateway_canonical_map_is_enforced(self):
        for kwargs in [{'address': 99}, {'scale': .1}, {'datatype': 'uint32'}, {'unit': 'kW'}, {'register_type': 'input'}]:
            point = replace(self.gateway.telemetry_points[0], **kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'Mappa PVGT'):
                xantrex_gt500_service.read_points(self.device, [point])
        self.client.read_holding_registers.assert_not_called()

    def test_gateway_is_not_accepted_on_serial_or_broadcast(self):
        self.device.transport = 'serial'
        with self.assertRaisesRegex(ValueError, 'Modbus TCP'):
            self.read()
        self.device.transport = 'tcp'
        self.device.connection_settings['unit_id'] = 0
        with self.assertRaisesRegex(ValueError, 'Unit ID'):
            self.read()

    def test_catalog_describes_real_capabilities(self):
        entries = [m for m in list_catalog_models() if m['brand'] == 'Xantrex' and m['model'] != 'GT Series']
        self.assertEqual(len(entries), 15)
        for entry in entries:
            operational = entry['model'] in PVGT_MODELS
            self.assertEqual(entry['capabilities']['has_active_power_limit'], operational)
            self.assertEqual(entry['capabilities']['supports_power_history'], operational)
            self.assertEqual(entry['command_count'], int(operational))
            if entry['model'] in GT500_NATIVE_MODELS:
                self.assertFalse(entry['capabilities']['supports_live_telemetry'])

    def test_discovery_never_identifies_gt500_from_a_zero_word(self):
        service = ProtocolTestService()
        for descriptor in service._get_discovery_descriptors('tcp'):
            for profile in descriptor.candidate_profiles:
                self.assertNotIn(profile[1], (*PVGT_MODELS, *GT500_NATIVE_MODELS))

    def test_metadata_survives_profile_overrides(self):
        self.device.profile_overrides = {'defaults': {'timeout_seconds': 3}}
        model = inverter_profile_resolver.resolve_for_device(self.device)
        self.assertEqual(model.catalog_meta['scope'], 'pvgt_mppt_control')

    def test_connection_success_reads_complete_profile(self):
        with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                   side_effect=lambda *a, **kw: kw['operation'](self.client)):
            result = ProtocolTestService().test_connection(ProtocolTestRequest(brand='Xantrex', model=self.gateway.model,
                protocol='modbus_tcp', transport='tcp', connection_settings={'host': '127.0.0.1'}))
        self.assertTrue(result.success)
        self.assertEqual(result.diagnostics['telemetry_values_read'], len(self.gateway.telemetry_points))


class XantrexGt500ControlTests(unittest.TestCase):
    read = XantrexGt500Tests.read

    def setUp(self):
        XantrexGt500Tests.setUp(self)
        self.device.connection_settings['xantrex_pvgt_control_enabled'] = True
        self.command = self.gateway.command_points[0]
        self.before = list(self.client.read_holding_registers.return_value.registers)
        self.client.write_registers.return_value = SimpleNamespace(isError=lambda: False, address=31, count=1)

    def response(self, limit=100, fault=0, status=4):
        words = list(self.before)
        words[31], words[3], words[2] = limit, fault, status
        return SimpleNamespace(registers=words, isError=lambda: False)

    def write(self, value=2):
        with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                side_effect=lambda *a, **kw: kw['operation'](self.client)), patch('app.services.xantrex_gt500_service.sleep'):
            return inverter_io_service.write_command(self.device, self.command, value)

    def test_delayed_readback_uses_fc16_one_word_and_confirms(self):
        self.client.read_holding_registers.side_effect = [self.response(), self.response(), self.response(2)]
        result = self.write()
        self.assertTrue(result.success)
        self.assertTrue(result.diagnostics['readback_confirmed'])
        self.assertFalse(result.diagnostics['physical_execution_confirmed'])
        self.client.write_registers.assert_called_once_with(31, [2], device_id=1)

    def test_unchanged_limit_does_not_write_eeprom(self):
        result = self.write(100)
        self.assertTrue(result.success)
        self.assertFalse(result.diagnostics['write_attempted'])
        self.client.write_registers.assert_not_called()

    def test_requires_commissioning_opt_in(self):
        for value in [False, 'true', 1, None]:
            self.device.connection_settings['xantrex_pvgt_control_enabled'] = value
            self.assertFalse(self.write().success)
        self.client.write_registers.assert_not_called()

    def test_fault_or_manual_mode_blocks_before_write(self):
        for response in [self.response(fault=53, status=7), self.response(status=5)]:
            self.client.read_holding_registers.return_value = response
            result = self.write()
            self.assertFalse(result.success)
            self.assertFalse(result.diagnostics['write_attempted'])
        self.client.write_registers.assert_not_called()

    def test_uncommissioned_firmware_cannot_write(self):
        self.client.read_holding_registers.return_value.registers[6] = 999
        self.assertFalse(self.write().success)
        self.client.write_registers.assert_not_called()

    def test_failed_write_is_not_replayed(self):
        self.client.write_registers.side_effect = ConnectionError('lost ACK')
        result = self.write()
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_attempted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.client.write_registers.assert_called_once()

    def test_ack_without_matching_readback_is_uncertain_failure(self):
        with patch('app.services.xantrex_gt500_service.monotonic', side_effect=[0, 0, 13]):
            result = self.write()
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_accepted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.assertIn('esito incerto', result.error)
        self.client.write_registers.assert_called_once()

    def test_wrong_ack_is_rejected(self):
        self.client.write_registers.return_value.address = 32
        self.assertFalse(self.write().success)

    def test_fractional_targets_quantize_to_one_percent(self):
        self.client.read_holding_registers.side_effect = [self.response(), self.response(3)]
        result = self.write(2.5)
        self.assertTrue(result.success)
        self.assertEqual(result.diagnostics['effective_percent'], 3)

    def test_bad_targets_and_map_cannot_write(self):
        for value in [-1, 101, float('nan'), float('inf')]:
            self.assertFalse(self.write(value).success)
        self.command = replace(self.command, address=85)
        self.assertFalse(self.write().success)
        self.client.write_registers.assert_not_called()

    def test_fast_and_essential_polls_include_fault_and_readback(self):
        for method in [lambda: inverter_io_service.read_telemetry(self.device, self.gateway, essential_only=True),
                lambda: inverter_io_service.read_active_power_only(self.device, self.gateway)]:
            with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                    side_effect=lambda *a, **kw: kw['operation'](self.client)):
                result = method()
            self.assertIn('fault_code', result.values)
            self.assertIn('active_power_limit', result.values)
            self.assertEqual(result.values['active_power_kw'], 33)

    def test_negative_dc_current_is_signed(self):
        self.client.read_holding_registers.return_value.registers[22] = 65534
        self.assertEqual(self.read().values['dc_current_a'], -2)

    def test_runtime_fault_is_distinct_from_communication_failure(self):
        from app.services.device_runtime import resolve_runtime_status
        cache = SimpleNamespace(telemetry=[SimpleNamespace(key='fault_code', value=53, quality='valid')])
        with patch('app.services.device_runtime.resolve_communication_state', return_value='online'), patch('app.services.device_runtime.resolve_data_freshness', return_value='fresh'):
            self.assertEqual(resolve_runtime_status(self.device, cache, Mock()), 'fault')


class FrisaGt500Tests(unittest.TestCase):
    setUp = XantrexGt500ControlTests.setUp
    write = XantrexGt500ControlTests.write

    def test_gt500_missing_consent_blocks_both_revisions_before_io(self):
        self.device.connection_settings.pop('xantrex_pvgt_control_enabled')
        for high in (0x0710, 0x0840):
            with self.subTest(high=high):
                self.client.read_holding_registers.return_value.registers[6] = high
                result = self.write(50)
                self.assertFalse(result.success)
                self.assertFalse(result.diagnostics['write_attempted'])
                self.client.read_holding_registers.assert_not_called()
                self.client.write_registers.assert_not_called()

    def test_changed_firmware_cannot_confirm_even_matching_limit(self):
        before = XantrexGt500ControlTests.response(self)
        after = XantrexGt500ControlTests.response(self, limit=50)
        after.registers[6] = 0x0840
        self.client.read_holding_registers.side_effect = [before, after]
        result = self.write(50)
        self.assertFalse(result.success)
        self.assertTrue(result.diagnostics['write_accepted'])
        self.assertFalse(result.diagnostics['readback_confirmed'])
        self.client.write_registers.assert_called_once()

    def test_pvgt_rejection_messages_and_combined_fleet_reason(self):
        from app.services.command_service import CommandService
        from app.services.fleet_dispatch_service import FleetDispatchService
        self.device.device_id = 'frisa'
        self.client.read_holding_registers.return_value.registers[6] = 0x0841
        for consent, expected in [(True, 'solo in lettura'), (False, 'Consenso PVGT')]:
            self.device.connection_settings['xantrex_pvgt_control_enabled'] = consent
            result = self.write(50)
            response = CommandService()._build_response(
                result.success, 'Modbus TCP command failed.', 'frisa', 'active_power_limit',
                result.diagnostics, record_audit=False)
            self.assertIn(expected, response.message)
        points = [SimpleNamespace(key='software_version_high', value=2113),
                  SimpleNamespace(key='software_version_low', value=3085)]
        with patch('app.services.fleet_dispatch_service.live_cache.get',
                   return_value=SimpleNamespace(telemetry=points)):
            reason = FleetDispatchService()._resolve_target(self.device, 50).eligibility_reason
            self.assertIn('0841/0C0D', reason)
            self.assertIn('disabilitato', reason)
        self.client.write_registers.assert_not_called()

    def test_gt500_field_readings_and_firmware_isolation(self):
        from app.services.fleet_dispatch_service import FleetDispatchService
        frame = [0,4,4,0,4,3,2112,3085,4,4,0,4,312,310,309,97,97,98,386,38,3,
                 670,63,415,500,0,0,54722,1489,0,0,100,0,0]
        self.client.read_holding_registers.return_value.registers = frame
        self.device.device_id = 'gt500-test'
        self.device.name = 'GT500'
        with patch('app.services.xantrex_gt500_service.connection_manager.execute_modbus_tcp',
                   side_effect=lambda *a, **kw: kw['operation'](self.client)):
            data = inverter_io_service.read_active_power_only(self.device, self.gateway)
        self.assertAlmostEqual(data.values['active_power_kw'], 38.6)
        self.assertEqual(data.values['active_power_limit'], 100)
        self.client.write_registers.assert_not_called()
        points = [SimpleNamespace(key='software_version_high', value=0x0710),
                  SimpleNamespace(key='software_version_low', value=0x0C0D)]
        with patch('app.services.fleet_dispatch_service.live_cache.get',
                   return_value=SimpleNamespace(telemetry=points)):
            self.assertEqual(FleetDispatchService()._resolve_target(self.device, 50).eligibility, 'eligible')

    def test_frisa_write_and_fleet_gate(self):
        from app.services.fleet_dispatch_service import FleetDispatchService
        frames = [XantrexGt500ControlTests.response(self, limit=n) for n in (100, 50)]
        for frame in frames:
            frame.registers[6] = 0x0840
        self.client.read_holding_registers.side_effect = frames
        self.assertTrue(self.write(50).success)
        self.client.write_registers.assert_called_once()
        self.device.device_id = 'frisa'
        points = [SimpleNamespace(key='software_version_high', value=2112.0),
                  SimpleNamespace(key='software_version_low', value=3085.0)]
        with patch('app.services.fleet_dispatch_service.live_cache.get',
                   return_value=SimpleNamespace(telemetry=points)):
            target = FleetDispatchService()._resolve_target(self.device, 50)
            self.assertEqual(target.eligibility, 'eligible')
        self.device.connection_settings.pop('xantrex_pvgt_control_enabled')
        self.assertEqual(FleetDispatchService()._resolve_target(self.device, 50).eligibility, 'ineligible')

    def test_gt500_targeted_discovery_requires_complete_known_frame(self):
        from app.schemas.protocol_schemas import DeviceDiscoveryTcpRequest
        payload = DeviceDiscoveryTcpRequest(host_start='127.0.0.1', host_end='127.0.0.1',
            port_start=502, port_end=502, unit_ids=[1], timeout_seconds=2, retries=0,
            preferred_brand='Xantrex', preferred_model=GT500_E_MODELS[0])
        with patch('app.services.connection_manager.connection_manager.execute_modbus_tcp',
                   side_effect=lambda *a, **kw: kw['operation'](self.client)):
            for high, expected in [(0x0840, 1), (0x0710, 1), (999, 0)]:
                self.client.read_holding_registers.return_value.registers[6] = high
                result = ProtocolTestService()._discover_tcp(payload)
                self.assertEqual(len(result.results), expected)
            self.client.read_holding_registers.return_value.registers = [0]
            self.assertFalse(ProtocolTestService()._discover_tcp(payload).results)
        self.client.write_registers.assert_not_called()
