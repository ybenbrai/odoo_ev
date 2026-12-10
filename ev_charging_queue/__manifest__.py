{
    "name": "EV Charging Queue",
    "summary": "Queue for the office EV chargers, synced with Smappee",
    "version": "1.0.0",
    "category": "Productivity",
    "author": "Youness",
    "license": "LGPL-3",
    "depends": ["mail", "hr_fleet"],
    "data": [
        "security/ir.access.csv",
        "data/ev_data.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "views/fleet_vehicle_views.xml",
    ],
    "application": True,
}
