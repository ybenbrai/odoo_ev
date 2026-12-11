{
    "name": "Charging - Invoicing",
    "summary": "Invoice the energy of charging sessions",
    "description": """
Invoice the charging sessions to the people who charged, or to the company set
on their user (e.g. a partner company sharing the building). Sessions are
invoiced on demand or automatically each month, one invoice per customer with a
line per session.
""",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "account"],
    "data": [
        "data/ev_charging_account_data.xml",
        "views/ev_charge_queue_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
    ],
}
