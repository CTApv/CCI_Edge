"""Reviewed native-channel programs. Never learn a writable profile from a PLC."""
import hashlib
import json
from pathlib import Path

CATALOG = Path(__file__).parent.parent / 'catalog'


def verify_profile(client, reference, *, check_code=True):
    from snap7.type import Block
    module = client.get_cpu_info().ModuleTypeName.decode('latin1').strip('\0 ')
    if module != reference['cpu_module']:
        raise ValueError('Tipo CPU diverso dal profilo verificato.')
    for name, expected in reference['blocks'].items():
        kind = Block.FB if name.startswith('FB') else Block.FC if name.startswith('FC') else Block.OB
        number = int(name[2:])
        try:
            actual = client.get_block_info(kind, number)
        except Exception as exc:
            raise ValueError(f'Programma PLC diverso dal profilo verificato ({name} non leggibile).') from exc
        for key in ('MC7Size', 'CheckSum'):
            if key in expected and int(getattr(actual, key)) != expected[key]:
                raise ValueError(f'Programma PLC diverso dal profilo verificato ({name}).')
        if check_code and 'mc7_sha256' in expected:
            uploaded = client.full_upload(kind, number)
            blob = bytes(uploaded[0] if isinstance(uploaded, tuple) else uploaded)
            size = int.from_bytes(blob[34:36], 'big')
            code = blob[36:36 + size]
            if (size != expected['MC7Size'] or len(code) != size
                    or hashlib.sha256(code).hexdigest() != expected['mc7_sha256']):
                raise ValueError(f'Codice PLC diverso dal profilo verificato ({name}).')
    for db, size in reference.get('db_sizes', {}).items():
        if client.get_block_info(Block.DB, int(db)).MC7Size != size:
            raise ValueError(f'Dimensione DB{db} diversa dal profilo verificato.')
    return reference


def select_profile(client, *, operational=False, reference=None):
    baseline = reference or json.loads((CATALOG / 'sinvert_s7_command_reference.json').read_text())
    candidates = [baseline]
    if operational and reference is None:
        candidates.append(json.loads((CATALOG / 'sinvert_s7_casale_reference.json').read_text()))
    errors = []
    for candidate in candidates:
        try:
            return verify_profile(client, candidate)
        except ValueError as exc:
            errors.append(str(exc))
    raise ValueError('Programma PLC non compatibile con i profili SINVERT: ' + '; '.join(errors))
