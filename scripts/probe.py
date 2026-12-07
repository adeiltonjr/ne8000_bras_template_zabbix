"""Portable read-only SQL/SNMP helpers. Credentials stay in local protected files."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

CONFIG = json.loads(Path('/etc/ne8k-vlan-monitor/config.json').read_text())
HOST_ID = int(CONFIG['host_id'])
if HOST_ID <= 0:
    raise RuntimeError('Configure host_id com o ID do host BRAS no Zabbix')


def sql(query):
    result = subprocess.run(
        ['mysql', '--defaults-extra-file=' + CONFIG['mysql_defaults_file'],
         '-NB', CONFIG['database'], '-e', query],
        capture_output=True, text=True, check=True, timeout=30,
    )
    return result.stdout.strip()


def walk(oid, timeout=45):
    community = Path(CONFIG['community_file']).read_text().strip()
    if not community or '\n' in community or '\r' in community:
        raise RuntimeError('Comunidade SNMP ausente ou invalida')
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        path = Path(directory) / 'snmp.conf'
        path.write_text('defCommunity ' + community + '\n')
        path.chmod(0o600)
        env = dict(os.environ, SNMPCONFPATH=directory, MIBS='')
        result = subprocess.run(
            ['snmpbulkwalk', '-v2c', '-On', '-t', '2', '-r', '1', '-Cr20',
             CONFIG['snmp_address'], oid],
            env=env, capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode:
            raise RuntimeError('Falha na consulta SNMP; verifique conectividade e comunidade')
        return result.stdout
