{
    "name": "Charging - Maintenance",
    "summary": "Turn charger problem reports into maintenance requests",
    "description": """
When someone reports a problem on a charger, a corrective maintenance request is
created for the maintenance team. The charger stays out of the queue until the
request is done or cancelled.
""",
    "version": "18.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "maintenance"],
    "data": [
        "views/ev_charger_views.xml",
        "views/maintenance_request_views.xml",
    ],
}
