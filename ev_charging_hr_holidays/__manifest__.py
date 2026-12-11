{
    "name": "Charging - Time Off",
    "summary": "Skip people on time off when calling the next one in the charging queue",
    "description": """
When a charger frees up, people who are on validated time off are not called:
their place is released and they get a short notice, so the charger goes to
someone who is actually at the office.
""",
    "version": "18.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "hr_holidays"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
}
