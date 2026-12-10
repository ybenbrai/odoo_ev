# EV Charging for Odoo 20

Share office EV chargers fairly, with one queue per work location.

| Module | Purpose |
| --- | --- |
| `ev_charging` | Chargers per work location, queue, Discuss pings, timeouts, manual mode |
| `ev_charging_smappee` | Syncs charger state, RFID and energy from the Smappee cloud |
| `ev_charging_fleet` | Matches charge cards to company cars and their drivers (auto-installed with Fleet) |

## Flow
1. All chargers taken? **Join the Queue** (defaults to your work location).
2. A charger frees up: the first in line is pinged in the location's Discuss channel and has N minutes to plug in, otherwise the next person is called.
3. The car is full while people wait: the driver is reminded to move it.

Drivers are identified by their charge card RFID (on the user or the Fleet vehicle). Unknown cards are learned the first time someone confirms "I Plugged In".
