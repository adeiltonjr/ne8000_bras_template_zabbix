#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0 || { echo 'Execute com sudo bash instalar.sh'; exit 1; }
for bin in python3 mysql snmpbulkwalk zabbix_sender systemctl; do
  command -v "$bin" >/dev/null || { echo "Dependencia ausente: $bin (veja README.md)"; exit 1; }
done
if test -e /usr/local/libexec/ne8k-vlan-monitor/vlan-monitor.py; then
  echo 'Ja existe uma instalacao. Nao sobrescrevi o coletor nem seu estado. Veja README.md.'
  exit 1
fi
install -d -m 700 /etc/ne8k-vlan-monitor /var/lib/ne8k-vlan-monitor
install -d -m 755 /usr/local/libexec/ne8k-vlan-monitor
install -m 644 probe.py vlan-monitor.py /usr/local/libexec/ne8k-vlan-monitor/
test -e /etc/ne8k-vlan-monitor/config.json || install -m 600 config.example.json /etc/ne8k-vlan-monitor/config.json
test -e /etc/ne8k-vlan-monitor/mysql.cnf || install -m 600 mysql.example.cnf /etc/ne8k-vlan-monitor/mysql.cnf
install -m 644 ne8k-vlan-monitor.service ne8k-vlan-monitor.timer /etc/systemd/system/
systemctl daemon-reload
echo 'Arquivos instalados. Configure os arquivos protegidos, execute --dry-run e so depois habilite o timer, conforme README.md.'
