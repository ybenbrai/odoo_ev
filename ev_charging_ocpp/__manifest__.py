{
    "name": "Charging - OCPP",
    "summary": "Connect any OCPP 1.6 charging station",
    "description": """
Connects charging stations speaking OCPP 1.6-J (Wallbox, Alfen, ABB, Easee, ...).

The stations connect to a small bridge (bridge/ocpp_bridge.py) that forwards their
messages to Odoo: who plugged in (charge card), whether the car is charging or full,
and the energy delivered. Plugging in, unplugging and calling the next person then
happen without anyone pressing a button.
""",
    "version": "17.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "license": "LGPL-3",
    "depends": ["ev_charging"],
    "data": [
        "data/ev_charging_ocpp_data.xml",
        "views/ev_charger_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
