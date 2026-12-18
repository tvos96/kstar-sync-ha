# KSTAR Sync for Home Assistant (unofficial)

Reads a KSTAR hybrid inverter and home battery from the KSTAR Sync portal (sync.ksdatacloud.com), the same data the KSTAR Sync app shows.

Read-only: it never changes settings on the inverter or battery.

## Sensors
- Battery state of charge (%)
- Battery power (W; positive = discharging, negative = charging), plus separate charge and discharge power
- House load, grid, inverter, PV (DC) and AC-coupled power (W)
- Energy counters from the portal (kWh): PV generation, grid purchase and sell, house consumption, battery charge and discharge (when the portal provides them)
- Status: system, inverter, battery, operating mode

Data refreshes every 60 seconds; the portal itself updates roughly every 5 minutes.

## Install
Add this repository as a custom repository (type: Integration) in the Home Assistant Marketplace or HACS, install **KSTAR Sync**, restart Home Assistant, then add the integration under Settings > Devices & services and log in with your KSTAR Sync account.

## Disclaimer
Not affiliated with KSTAR. The portal API is not public and may change.
