{
    "name": "Charging - Payroll",
    "summary": "Deduct the cost of office charging from payslips",
    "description": """
The cost of the charging sessions of each employee is added as an input on their
payslip, on the salary rule you choose (e.g. a deduction rule of your structure).
Sessions are marked as paid when the payslip is validated, so they are never
deducted twice.
""",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "hr_payroll"],
    "data": [
        "views/ev_charge_queue_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
