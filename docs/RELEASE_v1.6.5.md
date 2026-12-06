# v1.6.5 - Setpoint source rejection audit

When a CCI target has priority, clearing it through the manual API called the runtime event writer while the state update transaction still held SQLite's write lock. RCA logs showed `sqlite3.OperationalError: database is locked` and HTTP 500 for DELETE /api/fleet-control/setpoint.

The state transaction now commits before recording the rejection event, for both set and clear operations. Source priorities remain unchanged. The frontend displays the rejection reason when a clear leaves the target active.

Validation: 503 backend tests pass, including three regression cases using the real SQLite event writer; compile, frontend build and production/pilot Compose validation pass. Existing mocked audit tests did not cover nested SQLite writers.

RCA preflight: v1.6.2, three Xantrex online, CCI connected, target 100% from modbus_tcp_slave. Backup and rollback: /root/pv-guardian-backups/clear-setpoint-20261206-231853. No inverter target changes are required to validate the correction in isolation.
