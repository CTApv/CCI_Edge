import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.catalog.solaredge_catalog import build_solaredge_models, POWER_MODEL
from app.services.solaredge_power_service import solaredge_power_service

class SolarEdgePowerTests(unittest.TestCase):
    def setUp(self):
        self.point = build_solaredge_models()[1].command_points[0]
        self.device = SimpleNamespace(brand='SolarEdge', model=POWER_MODEL, protocol='modbus_tcp', transport='tcp', connection_settings={'host':'test', 'port':1502, 'unit_id':2})
        self.writes = []
        self.mode = [4,0]
        self.identity = 'SolarEdge'.ljust(32,'\0') + 'SE100K-RW00IBNC4'.ljust(32,'\0')
        self.observed = 73
        self.lost = False
    def read_holding_registers(self, address, **kwargs):
        words = {40004:[int.from_bytes(self.identity.encode()[i:i+2], 'big') for i in range(0,64,2)], 0xf142:[1,0], 0xf104:self.mode, 0xf001:[self.observed]}[address]
        return SimpleNamespace(isError=lambda:False, registers=words)
    def write_register(self, address, value, **kwargs):
        self.writes.append((address,value,kwargs))
        if self.lost: raise TimeoutError('lost response')
        return SimpleNamespace(isError=lambda:False, address=address, registers=[value])
    def run_write(self, value=73):
        with patch('app.services.solaredge_power_service.connection_manager.execute_modbus_tcp', side_effect=lambda *a,**kw:kw['operation'](self)) as manager:
            result = solaredge_power_service.write(self.device,self.point,value)
            if manager.called: self.assertEqual(manager.call_args.kwargs['retries'],0)
            return result
    def test_confirmed_reference(self):
        r=self.run_write(); self.assertTrue(r.success); self.assertTrue(r.diagnostics['readback_confirmed']); self.assertFalse(r.diagnostics['physical_execution_confirmed']); self.assertEqual(len(self.writes),1)
    def test_requires_commissioning(self):
        self.mode=[0,0]; self.assertFalse(self.run_write().success); self.assertEqual(self.writes,[])
    def test_wrong_identity_blocks(self):
        self.identity='Other'.ljust(64,'\0'); self.assertFalse(self.run_write().success); self.assertEqual(self.writes,[])
    def test_invalid_values_block(self):
        for value in [-1,101,12.5,float('nan'),True]: self.assertFalse(self.run_write(value).success)
        self.assertEqual(self.writes,[])
    def test_lost_response_never_replayed(self):
        self.lost=True; r=self.run_write(); self.assertFalse(r.success); self.assertEqual(r.diagnostics['stage'],'uncertain'); self.assertEqual(len(self.writes),1)
    def test_mismatch_is_failure(self):
        self.observed=100; self.assertFalse(self.run_write().success)
    def test_low_word_first(self):
        from app.services.inverter_io_service import inverter_io_service
        p=build_solaredge_models()[1].telemetry_points[-1]
        self.assertEqual(inverter_io_service._decode_register_value(point=p,registers=[4,0],start_address=p.address),4)


