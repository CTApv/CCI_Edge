"""Host-side checks. Read the existing database without changing the saved CCI settings."""
import json
from pathlib import Path
import sqlite3
import sys
import urllib.request


def migration(service):
    env = service["environment"]
    target = int(env["PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_PORT"])
    bind = str(env["PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_BIND"])
    if target != 15020 or bind.rsplit(":", 1)[-1] != "15020":
        return ""
    volume = next(v for v in service["volumes"] if v["target"] == "/var/lib/pv-edge-manager")
    db = Path(volume["source"]) / "pv_edge_manager.db"
    if not db.is_file():
        return ""
    conn = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='modbus_tcp_slave_config'").fetchone():
            return ""
        row = conn.execute(
            "SELECT port FROM modbus_tcp_slave_config WHERE singleton_key='default'"
        ).fetchone()
    finally:
        conn.close()
    if row and row[0] == 10502:
        return bind[:-5] + "10502"
    return ""


def verify(slave, ports):
    if not slave.get("docker_managed") or slave["host"] != "0.0.0.0":
        raise ValueError("CCI listener is not managed by Compose")
    if slave["enabled"] and not slave["running"]:
        raise ValueError("Enabled CCI listener did not start")
    ip, _, public = slave["docker_bind"].rpartition(":")
    mappings = ports.get(str(slave["port"]) + "/tcp") or []
    if not any(item["HostPort"] == public and (not ip or item["HostIp"] == ip.strip("[]"))
               for item in mappings):
        raise ValueError("Docker publication does not match CCI listener")


if __name__ == "__main__":
    data = json.load(sys.stdin)
    if sys.argv[1] == "plan":
        print(migration(data["services"]["backend"]))
    elif sys.argv[1] == "verify":
        with urllib.request.urlopen(sys.argv[2], timeout=5) as response:
            verify(json.load(response)["modbus_tcp_slave"], data)
    else:
        sys.exit("Unknown CCI check")
