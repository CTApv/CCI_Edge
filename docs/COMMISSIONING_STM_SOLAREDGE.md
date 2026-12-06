# STM SolarEdge ? commissioning 2026-12-04

Edge PVD0067403E037, Tailscale 100.84.176.45. Base image remains private GHCR v1.6.3.

Two SE100K-RW00IBNC4 SunSpec interfaces confirmed:

| Host | Port | Unit ID | Serial |
| --- | --- | --- | --- |
| 192.168.13.21 | 1502 | 2 | 7B064920 |
| 192.168.13.24 | 1502 | 1 | 7B064935 |

Both expose Common 1/65 and inverter 103/50. SolarEdge EU SE100K Synergy specification documents three power units per inverter. Two such inverter interfaces are therefore consistent with the user's expected six power units; individual Synergy unit serial numbers were not enumerated remotely.

Created two native Modbus TCP read-only devices. Dynamic SunSpec scaling covers power, total energy, temperature and frequency. Both online with zero read errors, approximately 63.03 and 60.60 kW at creation. There are now three configured app devices: the existing SMA Manager group (eight STP60) and these two SolarEdge interfaces. No duplicate child devices were added.

No SolarEdge power commands are exposed. These two devices are telemetry-only and do not participate in CCI power modulation. CCI slave remains 10.56.69.100:10502 unit 1; external CCI connectivity had not been established.

Catalog additions are local read-only bind mounts over the GHCR base image:

- /etc/pv-edge-manager/driver-overrides/solaredge-stm/solaredge_catalog.py
- /etc/pv-edge-manager/driver-overrides/solaredge-stm/inverter_catalog.py

The full catalog override is pinned to v1.6.3. Replace/remove these bindings when deploying an official image containing SolarEdge support; do not carry the full catalog blindly across upgrades. No GitHub release includes this local extension yet.

Backup, database snapshots, initial device list, created device IDs, rollback.py and measured overview snapshots: /root/pv-guardian-backups/stm-solaredge-20261204-103837. Its rollback removes only the two new SolarEdge devices and the catalog bindings, retaining the existing SMA configuration. The initial STM commissioning rollback inventory was also updated to cover all three app devices.

Validation: 493 backend tests passed with pinned pymodbus 3.12.1; dedicated tests cover dynamic scaling, unavailable-value sentinels and the read-only contract. Python compile passed. No inverter writes were sent.
## Release v1.6.4 - 2026-12-06

Root cause: the two installed SolarEdge profiles are intentionally telemetry-only local bind mounts, absent from the official v1.6.3 image. Both inverter endpoints expose F001=100, F142=[1,0], F104=[0,0], E000=0. Power Control Open Protocol v1.3 pages 3-4 requires AdvancedPwrControlEn=1, ReactivePwrConfig=4 and a commit for dynamic control. These devices use low word first for 32-bit settings.

The official image includes the legacy read-only model and an opt-in `SE100K Synergy (SunSpec, controllo potenza)` model. The addressed driver checks fresh manufacturer/model and commissioning settings, writes integer percentages 0..100 to F001 without retries, checks the response and reads the reference back. Broadcast is excluded. It never changes persistent power settings during normal dispatch. Register readback does not establish physical output compliance; a daytime production test is still required.

Deployment replaces the two local catalog bind mounts with image-native code. Preserve device IDs, endpoints and history. Backup: `/root/pv-guardian-backups/power-control-20261206-200106`, including SQLite backup snapshots, original Compose and rollback script. The old Compose remains in the previous release for rollback.

Commissioning status: F104 remains 0 on both units. Automated execution of persistent inverter configuration was rejected by the tool approval policy. The control driver will report commissioning required until inverter configuration is completed by an authorized operator.

Reference: https://www.haroldhalewijn.nl/wp-content/uploads/2023/08/Power-Control-Open-Protocol-for-SolarEdge-Inverters.pdf
