{
    "name": "EV Charging",
    "summary": "Share office EV chargers with a fair queue per work location",
    "description": """
EV Charging
===========
Manage the electric vehicle chargers of your work locations:

* one queue per work location, joined in one click
* the next person is pinged in Discuss when a charger frees up
* the turn passes to the next person if nobody plugs in on time
* drivers are reminded to move their car once it is full

Install a provider module (e.g. EV Charging - Smappee) to sync chargers automatically.
""",
    "version": "1.0",
    "category": "Human Resources/EV Charging",
    "author": "Youness",
    "license": "LGPL-3",
    "depends": ["hr", "mail"],
    "data": [
        "security/ev_charging_security.xml",
        "security/ir.access.csv",
        "data/ev_charging_data.xml",
        "views/ev_charger_views.xml",
        "views/ev_charge_queue_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "views/ev_charging_menus.xml",
    ],
    "application": True,
}
