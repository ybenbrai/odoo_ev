{
    "name": "Charging - Fleet",
    "summary": "Identify EV charging drivers from their company car charge card",
    "description": """
Store the charge card of each company car on the Fleet vehicle. When a session
starts with that card, the vehicle's driver is identified and the car is shown
on the charger.
""",
    "version": "17.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "hr_fleet"],
    "data": [
        "security/ev_charging_fleet_security.xml",
        "views/ev_charger_views.xml",
        "views/fleet_vehicle_views.xml",
    ],
    "auto_install": True,
}
