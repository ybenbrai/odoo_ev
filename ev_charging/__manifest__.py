{
    "name": "Charging",
    "summary": "Share EV chargers with a fair queue per office",
    "description": """
Charging
========
Share the electric vehicle chargers of your offices fairly.

* One queue per work location, with charging zones (e.g. P-1, P-2)
* The next person is pinged in Discuss when a charger frees up
* Missed turns pass to the next person; full cars and forgotten plugs are reminded
* "I'm leaving soon" releases the charger automatically after a configurable delay
* Live status banner with queue position and estimated wait
* QR code labels to act from the charger with a phone
* Reporting: energy, duration and waiting time per employee and per hour

Install a provider module (e.g. Charging - Smappee) to sync chargers automatically.
""",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo/",
    "license": "OPL-1",
    "price": 179.0,
    "currency": "EUR",
    "images": ["static/description/banner.png"],
    "depends": ["hr", "mail"],
    "data": [
        "security/ev_charging_security.xml",
        "security/ir.access.csv",
        "data/ev_charging_data.xml",
        "views/ev_charger_views.xml",
        "views/ev_charge_queue_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "views/hr_work_location_views.xml",
        "wizard/ev_charge_queue_join_views.xml",
        "views/ev_charging_menus.xml",
        "report/ev_charger_reports.xml",
    ],
    "demo": [
        "demo/ev_charging_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ev_charging/static/src/**/*",
        ],
        "web.assets_tests": [
            "ev_charging/static/tests/tours/**/*",
        ],
    },
    "application": True,
}
