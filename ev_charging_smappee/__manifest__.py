{
    "name": "EV Charging - Smappee",
    "summary": "Sync EV chargers with the Smappee cloud",
    "description": """
Reads the active charging sessions of Smappee charging stations every minute:
who plugged in (charge card RFID), whether the car is still charging or full,
and the energy delivered.
""",
    "version": "1.0",
    "category": "Human Resources/EV Charging",
    "author": "Youness",
    "license": "LGPL-3",
    "depends": ["ev_charging"],
    "data": [
        "views/ev_charger_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
