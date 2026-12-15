# Charging

**Fair sharing for chargers you share.**

Share office EV chargers fairly. The module replaces "who's next?" messages in chat with a real
queue per office: it calls the next person automatically, frees chargers that people forgot,
and pings drivers when their car is full. It can sync with the charging hardware.

<p align="center"><img src="ev_charging/static/description/icon_hi.png" width="120" alt="Charging"/></p>

---

## Contents

1. [Why](#why)
2. [Features](#features)
3. [Modules](#modules)
4. [Versions](#versions)
5. [Installation](#installation)
6. [Configuration](#configuration)
7. [Daily use](#daily-use)
8. [How it works](#how-it-works)
9. [Smappee integration](#smappee-integration) and [OCPP integration](#ocpp-integration)
10. [Fleet integration](#fleet-integration)
11. [Costs, billing and sustainability](#costs-billing-and-sustainability)
12. [Other integrations](#other-integrations)
13. [Security](#security)
14. [Adding another charger brand](#adding-another-charger-brand)
15. [Testing](#testing)
16. [Code structure](#code-structure)
17. [Known limitations](#known-limitations)
18. [Roadmap](#roadmap)

---

## Why

When an office has more electric cars than chargers, people usually organise in a chat channel.
A normal morning looks like this:

```text
08:02  Sofia   queue: sofia > lucas > emma
08:05  Lucas   lucas > emma > sofia?? I was first, I wrote it in the other thread
08:31  Emma    who is on charger 3?? not on the list
08:47  Sofia   @Lucas leaving in 2 min
08:58  Lucas   went out, it's raining, and someone already took the spot 🙃
09:10  Noah    my card is not working, anyone else?
09:12  Emma    can the white Polestar move? it's been full since 8
09:40  Léa     is someone still waiting or can I go?
```

This has some problems:

- someone has to watch the chat and tag the next person;
- a charger stays blocked when its driver forgets to move a full car;
- nobody knows how long the wait is;
- the list lives in several messages, so people disagree about who is next;
- the next person walks out (sometimes in the rain) and finds the spot already taken;
- there is no history, so nobody can tell who charges how much.

This module turns that habit into a workflow inside Odoo, where employees already work.

## Features

| | |
|---|---|
| **One queue per office** | One queue per work location (Brussels, Antwerp, Ghent…), joined in one click. Each location can have charging **zones** (e.g. `P-1`, `P-2`), and every message says where to go: *"go charge on **P-2 - Charger 3**"*. |
| **Automatic calling** | When a charger frees up, the first person in the queue is reserved for it and gets a personal notice, by email or in Odoo. They have *N* minutes to plug in, otherwise the turn passes to the next person. |
| **"I'm leaving soon"** | Tells the next person to get ready. The charger is released automatically after a configurable delay. If the car is still plugged in at that time, the driver is reminded to unplug. |
| **Car full reminder** | When the car stops drawing power and people are waiting, the driver is asked to move it. |
| **Notify me** | Get pinged when a charger frees up, without joining the queue. |
| **Bookings** | Book a charger for a time slot in a calendar. The queue keeps it free just before the slot, and when the slot starts it is reserved for you like a turn. |
| **Map view** | Each location as a floor plan, like the restaurant floor plan of Point of Sale: chargers in green (free), orange (reserved), blue (charging) and red (car full), with the driver's name and the time they leave. Administrators drag the chargers into place on a photo or drawing of the parking. |
| **Live status banner** | *"You're #2 in Brussels · about 35 min wait"*, *"Your turn! Plug in before 18:42"*, *"You're charging on P-1 - Charger 1 · 1h20"*. All screens refresh live through the Odoo bus. |
| **QR labels** | Print a label for each charger. Scanning it with a phone opens the charger with its buttons (*I plugged in*, *I'm leaving soon*, *I unplugged*, *Join queue*). |
| **Hardware sync** | With a provider module, the state, the driver (charge card RFID) and the energy are read from the charger every minute. |
| **Fleet aware** | Charge cards can be stored on the company car, so the driver is recognised from their vehicle. |
| **Reporting** | Energy, charging time and waiting time per employee and per month, plus the busiest hours of the day. |
| **Usage dashboard** | How busy each charger is, hour by hour, over the last 90 days: occupancy per location, day of the week and hour, to see the peaks and where more chargers would help. |
| **Energy costs** | A price per kWh per company or per location gives every session its cost. Chargers without a meter estimate the energy from their power. Everyone sees their own history in *My Sessions*. |
| **Who pays** | The company pays (costs only tracked), the sessions are **invoiced** (to the person or to a partner company), or the cost is **deducted from the payslip**. |
| **Home charging** | Employees declare the kWh charged at home each month with a meter photo; an expense is created at the reimbursement rate. |
| **Out of order** | Anyone can report a problem on a charger. It leaves the queue until it is back in service, and a maintenance request can be opened automatically. |
| **Time off aware** | People on time off are skipped when their turn comes, so the charger goes to someone at the office. |
| **Sustainability** | Electric distance and CO2 avoided compared to fuel cars, per session, month and location, with your own emission factors. |
| **Multi-company** | Chargers, queues and reports are isolated per company. |

## Modules

| Module | Depends on | Purpose |
|---|---|---|
| `ev_charging` | `hr`, `mail` | Core: chargers, zones, queues, notifications, banner, QR labels, reporting. Works on its own in **manual mode** (people use the buttons). |
| `ev_charging_smappee` | `ev_charging` | Smappee provider: syncs charger state, card RFID and energy from the Smappee cloud. |
| `ev_charging_ocpp` | `ev_charging` | OCPP 1.6 provider: any station speaking OCPP (Wallbox, Alfen, ABB, Easee…) through a small bridge. |
| `ev_charging_fleet` | `ev_charging`, `hr_fleet` | Matches charge cards to Fleet vehicles and their drivers. **Installed automatically** when Fleet and Charging are both installed. |
| `ev_charging_account` | `ev_charging`, `account` | Invoices charging sessions, on demand or every month, one invoice per customer. |
| `ev_charging_hr_payroll` | `ev_charging`, `hr_payroll` (Enterprise) | Deducts the cost of charging from payslips, on a salary rule you choose. |
| `ev_charging_hr_expense` | `ev_charging`, `hr_expense` | Reimburses home charging through monthly expense declarations. |
| `ev_charging_maintenance` | `ev_charging`, `maintenance` | Turns problem reports into maintenance requests; the charger is back in service when they are closed. |
| `ev_charging_hr_holidays` | `ev_charging`, `hr_holidays` | Skips people on time off when calling the next person. |

Every integration is optional: switch it on in *Charging → Configuration → Settings → Integrations*.

Odoo versions: **17.0, 18.0, 19.0 and 20.0** (one branch each, see below). Edition: Community or Enterprise (Enterprise is only needed for Payroll).

## Versions

| Branch | Odoo | Tests | Notes |
|---|---|---|---|
| `main` | 20.0 | 65 | Development branch; new work lands here first. |
| `20.0` | 20.0 | 65 | Same as `main`. |
| `19.0` | 19.0 | 66 | Owl 2 web client; payroll deduction uses a payslip input type. |
| `18.0` | 18.0 | 66 | Same as 19.0, with SQL constraints, an app category instead of a privilege, and contracts in Payroll. |
| `17.0` | 17.0 | 66 | Same as 18.0, with tree views, classic URLs (`/web#action=…`) and no bus unsubscribe. |

Test counts include the two UI tours. 19.0, 18.0 and 17.0 have one more test than 20.0: employees setting their own charge card.
Odoo 17 and 18 do not run on Python 3.13 or later: use Python 3.12.


## Installation

```bash
# 1. Put this repository next to your Odoo sources and add it to the addons path
./odoo-bin -d <db> --addons-path=addons,../enterprise,../odoo_ev -i ev_charging

# 2. Optional: hardware sync with Smappee, or with any OCPP 1.6 station
./odoo-bin -d <db> --addons-path=... -i ev_charging_smappee
./odoo-bin -d <db> --addons-path=... -i ev_charging_ocpp
```

Or install **Charging** from *Apps* (update the apps list first). Python dependencies: none
beyond Odoo's own (`requests` is already required by Odoo).

### Demo data

On a database created with demo data (`--with-demo`), the module adds a ready-to-show setup:
offices **Brussels** (3 chargers, all busy, one car full) and **Antwerp** (zones P-1 and P-2, 3 chargers),
5 employees, 2 people waiting in Brussels (including *Marc Demo*, so his banner shows *#2 in line*), and
about 90 finished sessions over the last 30 days, so the reporting already has data.

## Configuration

All configuration is under **Charging → Configuration** and needs the
**Charging / Administrator** group (admins have it by default).

### 1. Work locations

Chargers belong to an HR **work location** (*Employees → Configuration → Work Locations*, or
*Charging → Configuration → Work Locations*). Employees automatically use the queue of the
work location on their employee record.

### 2. Chargers

*Charging → Chargers → New*

| Field | Example | Notes |
|---|---|---|
| Name | `Charger 3` | |
| Work Location | `Antwerp` | Sets which queue the charger serves. |
| Zone | `P-2` | Optional. Shown in every message, used for sorting and grouping. |
| Provider | `Manual` / `Smappee` / `OCPP` | Manual: state changes through the buttons. Smappee: synced every minute. OCPP: pushed live by the station. |
| Charge Point ID | `ALFEN-0042` | Only for OCPP chargers: the last part of the URL the station connects to. |
| Smappee Serial Number | `6000012345` | Only for Smappee chargers. |

### 3. Settings

*Charging → Configuration → Settings* (needs the *Administration / Settings* right)

| Setting | Default | Meaning |
|---|---|---|
| Where Employees Can Charge | Any location | **Any location**: everyone can charge and queue at every office. **Own work location only**: employees use their own office, plus the locations marked *Open to Other Employees* and the extra locations set on their user. Set per company. |
| Max Queues per Person | 1 | How many location queues one person can wait in at the same time. As soon as they plug in somewhere, their other places are released automatically. Set per company. |
| Plug-in Timeout | 10 min | Time the called person has to plug in before the next one is called. |
| Leaving Delay | 2 min | Time between *I'm leaving soon* and the automatic release. |
| Car Full Reminder | 15 min | How long a car can stay full while people wait before its driver is reminded. |
| Longest Booking | 4 h | How long one booking can last. |
| Keep Free Before a Booking | 30 min | How long before a booking the queue stops sending people to the booked charger, so it is free when the slot starts. |
| Smappee API Credentials | | Client ID, secret, username, password. See [Smappee integration](#smappee-integration). |
| Energy Costs | Off | Shows costs everywhere. Set the **price per kWh** of the company; work locations can override it. |
| Who Pays | The company pays | **The company pays**, **Invoice the sessions** (with `ev_charging_account`) or **Deduct from the payslips** (with `ev_charging_hr_payroll`). Set per company. |
| Sustainability | Off | Shows the CO2 report. Factors: fuel car emissions (120 g/km), electricity emissions (150 g/kWh, 0 for green energy), average consumption (18 kWh/100 km). |
| Home Charging | | Reimbursement rate per kWh (with `ev_charging_hr_expense`). |
| Skip People on Time Off | On | With `ev_charging_hr_holidays`. Set per company. |
| Integrations | | Install the optional modules from here. |

### 4. Access exceptions (only with "Own work location only")

- **Per location**: *Work Location → Open to Other Employees* lets everybody charge there (e.g. the
  head office is open to all, satellite offices are not).
- **Per person**: *Users → user → Charging → Can Also Charge At* lists the extra locations
  allowed for that person (e.g. someone who works between two offices).

| Organisation | Setup |
|---|---|
| Fully flexible (work and charge anywhere) | *Any location*, max queues 2 or more |
| Each office keeps its chargers | *Own work location only*, max queues 1 |
| Some offices open to all | *Own work location only* + *Open to Other Employees* on those locations |
| A few travelling employees | *Own work location only* + *Can Also Charge At* on their users |

### 5. Charge cards (optional, for synced chargers)

The card used to start a session tells Odoo who is charging. The module looks for the card in
this order:

1. on a **Fleet vehicle** (*Fleet → vehicle → Charge Card RFID*), which gives the vehicle's driver;
2. on the **user** (*My Preferences → Charging*, or the user form for admins).

Nobody has to type card numbers: the first time a driver confirms an unknown session with
*I Plugged In*, the card is **learned** and saved on their only company car, or on their user.

### 6. Map

*Charging → Map* shows every location as a plan. To make it match the real parking:

1. upload a **Parking Plan** image on the work location (a drawing or an aerial photo);
2. open the map and **drag each charger** to its spot (administrators only). Positions are saved
   at once, in % of the plan, so they stay right on every screen size.

Without an image, the chargers are laid out on a grid. Clicking a charger opens it with its usual
buttons.

### 7. QR labels

Select chargers in the list view, then *Print → Charger QR Labels*. Stick each label on its
charger.

## Daily use

### Employees

| I want to… | Where | What happens |
|---|---|---|
| Charge, and a charger is free | Charger card → **I Plugged In** (or plug in a synced charger) | The charger is yours. A charging session is recorded. |
| Charge, but all chargers are taken | Banner or menu → **Join the Queue** (or **Join Queue** on a busy charger) | You get a place in your office's queue. The banner shows your position and estimated wait. |
| Know when it's my turn | Notification (email or Odoo inbox) | *"@you you can go charge on P-2 - Charger 3! You have 10 min to plug in."* |
| Leave | Charger card → **I'm Leaving Soon** | The next person is told to get ready. The charger is released after the leaving delay. |
| Free the charger now | Charger card → **I Unplugged** | The next person is called right away. |
| Be pinged without queueing | Busy charger card → **Notify Me** | You get a ping as soon as a charger is free at your location. |
| Give up my place | Banner → **Leave queue** | The next person moves up. |
| Book a slot | **Book a Charger** → pick a slot in the calendar | The charger is kept free just before your slot. When it starts, it is reserved for you and you have the plug-in timeout to plug in. |
| Cancel a booking | Booking → **Cancel Booking** | The slot is freed; a charger already reserved for you goes back to the queue. |

### Managers

- **Reporting**: energy, duration and waiting time per employee, month and hour of day.
- **Charger Usage** (*Reporting → Charger Usage*): occupancy per location, charger, day of the week
  and hour of day, over the last 90 days. Idle hours count too, so the averages are the real share
  of time the chargers are in use. Opens on the last 30 days, weekdays and office hours.
- **Bookings**: managers can book for anyone, move or cancel any booking.
- Managers can release any charger, start a session for the reserved person, sync chargers on
  demand (*Sync Now* in the list view) and archive chargers. Archiving a charger never costs anyone
  their place in the queue.

### Notifications

Every event is logged in the **chatter** of the charger concerned (calls, who plugged in,
reservations, departures), as notes that are never emailed: the charger's history. The person
concerned also gets a **personal notice**, the way they chose in their preferences
(*Notification: By Emails* or *In Odoo*, which also reaches the mobile app).

| Event | Message |
|---|---|
| Your turn | *@Lucas you can go charge on P-2 - Charger 3! You have 10 min to plug in.* |
| Someone leaves | *Sofia is leaving P-1 - Charger 1 in 2 min, get ready @Lucas!* |
| Turn missed | *Lucas didn't plug in on time, their turn goes to the next one.* |
| Charger taken by someone else | *Charger 3 was taken by Noah, @Lucas you keep your place at the top.* |
| Car full | *@Sofia your car on Charger 1 looks full (32.4 kWh).* |
| Car full while people wait | *@Sofia your car on Charger 1 has been full for 15 min, please move it.* |
| Still plugged in after leaving | *@Sofia your car is still plugged in on Charger 1, please unplug it.* |
| Charger free (watchers) | *@Léa a charger is free in Antwerp!* |
| Booking starts | *@Lucas your booking starts: go charge on P-2 - Charger 3! You have 10 min to plug in.* |
| Booked charger still in use | *@Sofia Lucas booked P-2 - Charger 3 from now, please free it as soon as you can.* |

## How it works

### Charger states

```mermaid
stateDiagram-v2
    [*] --> free
    free --> reserved: someone is waiting\n(next person called)
    free --> charging: plugged in / "I Plugged In"
    reserved --> charging: called person plugs in
    reserved --> free: timeout, "Leave queue", archive
    charging --> full: car stops drawing power (provider)
    full --> charging: car draws power again
    charging --> free: unplugged / "I Unplugged" / leaving delay
    full --> free: unplugged / "I Unplugged" / leaving delay
```

### Queue entry states

`waiting` → `called` → `charging` → `done`, or `expired` (missed turn) / `cancelled` (left).
Entries are never deleted: finished entries make up the session history (`started_at`,
`ended_at`, `energy_kwh`, `wait_minutes`, `duration_minutes`) used by the reporting.

### Bookings

`booked` → `started` → `done`, or `missed` / `cancelled`. Two open bookings can't overlap on the
same charger or for the same person.

- Before the slot (the *Keep Free Before a Booking* delay), the queue no longer sends anyone to the
  charger; other free chargers keep serving the queue.
- When the slot starts, the person is reserved on the charger exactly like a called queue entry, with
  the same plug-in timeout. If the charger was reserved for someone in the queue, that person goes
  back to the top of the queue. If someone is still charging, they are asked to free it and the
  booking starts as soon as they leave.
- The booking is `done` when the session ends, and `missed` when the person doesn't plug in on time
  or the slot ends before the charger is free.

### The one-minute cron

`Charging: sync chargers and dispatch queues` runs `ev.charger._cron_sync()` every minute:

1. **Sync** each non-manual charger with its provider. Each charger runs in its own savepoint,
   so one failing charger never blocks the others.
2. **Expire** turns whose plug-in time is over.
3. **Remind** drivers of full cars when someone is waiting.
4. **Release** chargers whose leaving delay is over (manual chargers), or remind the driver to
   unplug (synced chargers).
5. **Dispatch**: start the bookings whose slot began, then call the next person for every free
   charger, or ping the watchers.

Every user action also dispatches right away, so manual chargers don't have to wait for the
cron.

The cron is light on databases that don't use it. It is active only while there are chargers, and
each run stops at once when there is nothing to do (no synced charger, no pending turn, no
announced departure, no full car, no booking starting).

### Wait estimate

For the *n*-th person at a location with *c* chargers, the estimate takes the remaining time of
the charger that should free up for them (average session minus time already spent), plus one
average session per full round of chargers. The average comes from the last 30 sessions at that
location, or 90 minutes when there is no history yet. It is an estimate, not a promise.

## Smappee integration

The provider uses the **public Smappee API v3**, read only:

| Call | Use |
|---|---|
| `POST /dev/v3/oauth2/token` (password grant) | Access token, cached until it expires. Renewed and retried once on a `401`. |
| `GET /dev/v3/chargingstations/{serial}/sessions?range=…&active=true` | Active session of a charging station (7-day look-back). |

Smappee status → module status:

| Smappee | Module |
|---|---|
| `INITIAL`, `STARTED`, `CHARGING` | charging |
| `SUSPENDED` | car full |
| `STOPPING` | unchanged (no false "car full" ping) |
| `STOPPED` / no session | free |

**Getting credentials:** ask Smappee support (support@smappee.com) or your Smappee business
contact (info@smappee.com) for a *client ID* and *client secret*, then use the login of the
Smappee account that manages the chargers. Smappee doesn't offer a public sandbox. The module
never controls the chargers, it only reads, so testing against the real installation is safe.

## OCPP integration

`ev_charging_ocpp` connects any charging station speaking **OCPP 1.6-J**, the open protocol of
most brands (Wallbox, Alfen, ABB, Easee, Schneider…). The station pushes its state live: who
plugged in (charge card), whether the car charges or is full, and the energy delivered.

OCPP stations open a WebSocket to a central system, which Odoo cannot host. A small bridge does
it and forwards every message to Odoo over HTTPS:

```
station ──ws://bridge:9000/<charge point id>──▶ ocpp_bridge.py ──POST /ev_charging/ocpp/<id>──▶ Odoo
```

1. In *Settings → Charging → OCPP*, set a **Bridge Token** (any long random string).
2. Run the bridge on a server the stations can reach (Python 3.10+):

   ```bash
   pip install websockets
   EV_CHARGING_OCPP_TOKEN=<the token> \
       python ev_charging_ocpp/bridge/ocpp_bridge.py --odoo-url https://mycompany.odoo.com --port 9000
   ```

   Put it behind a TLS proxy (`wss://`) when the stations reach it over the internet.
3. In each station's configuration, set the central system URL to `ws://<bridge>:9000/<charge point id>`,
   and create the charger in Odoo with provider **OCPP** and the same **Charge Point ID**.

OCPP status → module status: `Charging` → charging, `SuspendedEV` / `SuspendedEVSE` → full;
`StartTransaction` starts the session, `StopTransaction` ends it with the final meter reading, and
the next person is called right away. Every card is accepted by the station: the queue rules decide
who the session belongs to. Unknown charge point IDs and requests without the token are refused.

## Fleet integration

With `ev_charging_fleet` (installed automatically with Fleet):

- *Fleet → Vehicle → Charge Card RFID* stores the card of each company car (unique per vehicle);
- the driver is found through the vehicle's driver employee, or its driver contact;
- the car (brand, model, plate) is shown on the charger card;
- a card on a pool car (no driver) is never learned onto whoever claims the session.

Employees don't need Fleet access: the lookup runs on the server, and only the car name is shown
to them.

## Costs, billing and sustainability

**Cost of a session.** When a session ends, the price per kWh of its location (or the company's) is
stored on it, so later price changes never rewrite the past. The energy comes from the charger's
meter; for manual chargers with a **Charging Power (kW)**, it is estimated as power × charging time
and flagged *estimated*.

**Who pays.**

| Policy | What happens |
|---|---|
| The company pays | Costs are only tracked (reporting, *My Sessions*). |
| Invoice the sessions | *Reporting → Sessions → select → Actions → Create Invoices*, or every month automatically. One draft invoice per customer, a line per session (kWh × price). The customer is the person, or the **Invoice Charging To** partner set on their user (e.g. their employer in a shared building). |
| Deduct from the payslips | The unpaid cost up to the end of the pay period becomes an input on the **Charging Deduction Rule** you choose (it must be in the employee's salary structure and deduct its input). The sessions are linked to the payslip when it is validated, so they are never deducted twice. |

**Home charging.** *Charging → Home Charging → Declare*: month, kWh and a meter photo. A draft
expense is created at the configured rate and follows the normal expense approval. One declaration
per person and month.

**Sustainability.** For each session: electric distance = kWh × 100 / consumption, and CO2 avoided =
distance × fuel car emissions − kWh × electricity emissions. *Reporting → Sustainability* shows the
cumulated CO2 avoided month after month, per location.

## Other integrations

**Out of order and maintenance.** *Report a Problem* on a charger takes it out of the queue: a called
person keeps their place for the next charger, and the Charging administrators are notified.
Administrators press *Back in Service*. With `ev_charging_maintenance`, a corrective maintenance
request is created on the charger's equipment (created the first time), and the charger returns to
the queue when its last open request is done or cancelled.

**Time off.** With `ev_charging_hr_holidays`, when someone's turn comes while they are on validated
time off, their place is released with a short notice and the next person is called.

## Security

| Who | Can |
|---|---|
| **Employee** (`base.group_user`) | See the chargers and queues of their companies. Join or leave the queues they are allowed to use (see the access policy), and use the buttons on their own charger. They cannot edit queue entries or chargers directly. |
| **Charging / Administrator** (and Fleet managers, with `ev_charging_fleet`) | Create, edit and archive chargers. Act on any charger. Access reporting. |
| **Settings administrator** | Charging settings and Smappee credentials. |

Access rules use Odoo 20 `ir.access` records, including company isolation. Employees act only
through checked methods (`action_*`). Every privileged write is done server-side after an explicit
permission check. Charge cards are unique per user and per vehicle, and the RFID of a live
session is visible to administrators only.

## Adding another charger brand

The core module knows nothing about hardware. A provider is a small module that adds a
`provider` value and implements one method:

```python
class EvCharger(models.Model):
    _inherit = "ev.charger"

    provider = fields.Selection(selection_add=[("acme", "ACME")], ondelete={"acme": "set default"})
    acme_station_id = fields.Char()

    def _fetch_session(self):
        if self.provider != "acme":
            return super()._fetch_session()
        raw = ...  # call the brand's API; raise UserError on failure
        if not raw:
            return None  # nothing plugged in
        return {
            "status": "charging",     # or "suspended" (car full), anything else keeps the state
            "rfid": raw["card"],      # optional, identifies the driver
            "start": start_datetime,  # optional, UTC naive datetime
            "start_reading": 12.3,    # optional, kWh meter at start
            "current_reading": 20.1,  # optional, kWh meter now
        }
```

Everything else (queue, pings, reminders, reporting) works without further code. See
`ev_charging_smappee` for a complete example, including token caching and error handling.

## Testing

```bash
./odoo-bin -d <test_db> --addons-path=addons,../enterprise,../odoo_ev \
    -i ev_charging,ev_charging_smappee,ev_charging_ocpp,ev_charging_fleet,ev_charging_account,ev_charging_hr_payroll,ev_charging_hr_expense,ev_charging_maintenance,ev_charging_hr_holidays \
    --test-tags /ev_charging,/ev_charging_smappee,/ev_charging_ocpp,/ev_charging_fleet,/ev_charging_account,/ev_charging_hr_payroll,/ev_charging_hr_expense,/ev_charging_maintenance,/ev_charging_hr_holidays \
    --stop-after-init
```

The suite has 94 tests (92 without the UI tours):

- **Queue logic:** join and dispatch, per-location queues, expiry, leaving, archiving and deleting chargers, wait estimates, zones, watchers, session history, access policy, several queues at once.
- **Bookings:** the charger is reserved when the slot starts and the session closes the booking, overlaps and longest booking, booking only for yourself, the queue keeps a booked charger free, a busy charger at the start, a queue reservation handed back, missed and cancelled bookings.
- **Usage dashboard:** occupancy split over the hours a session covers, idle hours counted, managers only.
- **Security:** employees cannot edit entries, cannot use two chargers, and only managers can sync; a sync that changes nothing does not reload open screens; charge cards and other people's sessions stay private; one open place per queue, enforced in the database.
- **Smappee (HTTP fully mocked, no network):** session lifecycle, `401` token renewal, bad payloads, `STOPPING`, still plugged in after leaving.
- **OCPP:** boot, heartbeat, full session from card to final meter reading, energy in Wh or kWh, full car, unknown card claimed, the HTTP endpoint (token, unknown station, bad payload) and the bridge framing.
- **Fleet:** driver from vehicle, partner-only driver, card learning, pool cars.
- **Costs and sustainability:** measured and estimated energy, location and company prices, price snapshot, CO2 avoided.
- **Integrations:** invoices per customer (invoicing rights needed) and monthly cron, where one failing company does not block the others, payslip deduction paid once, even with overlapping payslips, refunds give the sessions back, changing who pays does not bill the past, home charging expenses, maintenance requests (also for another company) and back in service, time off skipping.
- **UI tours:** status banner, Join and Leave from the browser; map colours and click-through (need headless Chrome).

Code style: Odoo's `ruff` configuration.

Translations: French (`fr.po`) and Dutch (`nl.po`) are included. Each module also ships an `i18n/<module>.pot` template, exported with
`./odoo-bin --addons-path=... i18n export -d <db> <module>`.

## Code structure

```
ev_charging/
├── models/
│   ├── ev_charger.py           # charger, state machine, dispatch, cron, provider hooks
│   ├── ev_charge_queue.py      # queue entries, session history, status banner data
│   ├── ev_charger_booking.py   # time slot bookings
│   ├── ev_charging_usage_report.py  # hourly occupancy (SQL view)
│   ├── hr_work_location.py     # watchers and parking plan
│   ├── res_users.py            # charge card, allowed locations, access policy check
│   ├── res_company.py          # access policy, max queues, energy price, billing policy, CO2 factors
│   └── res_config_settings.py  # delays, costs, sustainability, integrations
├── wizard/                     # location picker for "Join the Queue", problem report
├── views/                      # kanban, list, form, calendar, search, pivot, graph, settings, menus
├── report/                     # QR labels
├── security/                   # groups and ir.access rules
├── data/                       # cron
├── static/src/                 # live-refresh views, status banner and map (Owl)
├── static/tests/tours/         # UI tour
└── tests/
ev_charging_smappee/
├── models/ev_smappee_api.py    # Smappee API client
├── models/ev_charger.py        # provider implementation
└── views/, tests/
ev_charging_ocpp/
├── bridge/ocpp_bridge.py       # WebSocket bridge between the stations and Odoo
├── controllers/main.py         # endpoint the bridge posts to
├── models/ev_charger.py        # provider implementation, OCPP 1.6 messages
└── views/, tests/
ev_charging_fleet/
├── models/                     # card on fleet.vehicle, driver lookup, card learning
└── views/, tests/
ev_charging_account/            # invoices from sessions, monthly cron
ev_charging_hr_payroll/         # payslip input on the chosen salary rule
ev_charging_hr_expense/         # home charging declaration wizard and expense product
ev_charging_maintenance/        # maintenance requests for reported problems
ev_charging_hr_holidays/        # skip people on time off
```

## Known limitations

- **Battery percentage:** AC wallboxes don't receive the car's state of charge (only DC fast
  chargers and ISO 15118 do), so the module shows energy delivered (kWh) and duration, not a
  battery %.
- **Dual-connector stations:** Smappee sessions don't say which connector they are on. Declare one
  charger per station until this is confirmed with Smappee.
- **Energy while charging:** depends on whether Smappee updates `stopReading` during the session.
- **Estimated energy:** for manual chargers, power × time overestimates sessions where the car was
  full before it was unplugged. Use a synced charger for exact billing.
- **Payroll:** localizations name their deduction differently, so it is chosen in the settings: a salary rule
  of the employees' structure on 20.0, a payslip input type (deducted by a rule of the structure) on 17.0 to 19.0.
- **Free charger in the first minute:** a charger freed by the provider can be taken by anyone in
  the minute before the next person is called.

## Roadmap

- Import the charge cards already whitelisted in Smappee, and auto-discover the charging stations.
- OCPP: remote start and stop, and smart charging profiles to share the building's power.
- Estimated battery % from the car model's battery capacity and a "charge until" target.

---

**License:** LGPL-3 · **Author:** Youness
