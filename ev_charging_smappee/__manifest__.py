{
    "name": "Charging - Smappee",
    "summary": "Sync EV chargers with the Smappee cloud",
    "description": """
Reads the active charging sessions of Smappee charging stations every minute:
who plugged in (charge card RFID), whether the car is still charging or full,
and the energy delivered.
""",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging"],
    "data": [
        "views/ev_charger_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
