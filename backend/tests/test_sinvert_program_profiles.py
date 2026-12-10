import hashlib
import json
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from app.services.sinvert_program_profiles import CATALOG, select_profile, verify_profile


class ProgramProfilesTests(unittest.TestCase):
    def setUp(self):
        self.code = b'\x65\x00'
        self.profile = {'id': 'reviewed', 'cpu_module': 'CPU 315-2 DP',
                        'blocks': {'FC500': {'MC7Size': 2, 'CheckSum': 10,
                                   'mc7_sha256': hashlib.sha256(self.code).hexdigest()}},
                        'db_sizes': {'511': 64}}
        self.client = SimpleNamespace(
            get_cpu_info=lambda: SimpleNamespace(ModuleTypeName=b'CPU 315-2 DP'),
            get_block_info=lambda kind, n: SimpleNamespace(MC7Size=64 if n == 511 else 2, CheckSum=10),
            full_upload=lambda *args: (bytearray(bytes(34) + b'\0\2' + self.code), 38))

    def test_exact_mc7_accepts_tuple_upload(self):
        self.assertIs(verify_profile(self.client, self.profile), self.profile)

    def test_changed_code_rejected_even_with_matching_metadata(self):
        self.client.full_upload = lambda *args: bytes(34) + b'\0\2\0\0'
        with self.assertRaisesRegex(ValueError, 'Codice PLC'):
            verify_profile(self.client, self.profile)

    def test_truncated_upload_and_wrong_db_size_rejected(self):
        self.client.full_upload = lambda *args: bytes(34) + b'\0\2'
        with self.assertRaises(ValueError):
            verify_profile(self.client, self.profile)
        self.client.get_block_info = lambda *args: SimpleNamespace(MC7Size=2, CheckSum=10)
        with self.assertRaisesRegex(ValueError, 'DB511'):
            verify_profile(self.client, self.profile, check_code=False)

    def test_casale_is_only_candidate_for_operational_native_channel(self):
        def verify(client, profile):
            if profile.get('id') == 'casale-1700-ms-v1.31':
                return profile
            raise ValueError('Programma diverso')
        with patch('app.services.sinvert_program_profiles.verify_profile', side_effect=verify):
            with self.assertRaises(ValueError):
                select_profile(self.client)
            self.assertEqual(select_profile(self.client, operational=True)['id'], 'casale-1700-ms-v1.31')
            with self.assertRaises(ValueError):
                select_profile(self.client, operational=True, reference=self.profile)

    def test_periodic_check_keeps_metadata_checks_without_upload(self):
        self.client.full_upload = lambda *args: self.fail('Periodic check must not upload all blocks')
        verify_profile(self.client, self.profile, check_code=False)
        changed = deepcopy(self.profile)
        changed['blocks']['FC500']['CheckSum'] = 11
        with self.assertRaises(ValueError):
            verify_profile(self.client, changed, check_code=False)

    def test_casale_manifest_covers_receive_watchdog_and_regulator(self):
        profile = json.loads((CATALOG / 'sinvert_s7_casale_reference.json').read_text())
        self.assertTrue({'OB1', 'OB35', 'FC350', 'FC360', 'FC500', 'FC501', 'FB570', 'FB572'} <= profile['blocks'].keys())
        self.assertNotIn('FB232', profile['blocks'])
        for block in profile['blocks'].values():
            self.assertEqual(len(bytes.fromhex(block['mc7_sha256'])), 32)


if __name__ == '__main__':
    unittest.main()
