{
    "name": "Charging - Home Charging",
    "summary": "Reimburse the charging of company cars at home through Expenses",
    "description": """
Employees declare the energy they charged at home each month, with a photo of the
meter. An expense is created at the reimbursement rate per kWh set in the
Charging settings, and follows the usual expense approval.
""",
    "version": "18.0.1.0.0",
    "category": "Human Resources/Charging",
    "author": "Youness",
    "maintainer": "Youness",
    "website": "https://ybenbrai.github.io/charging-odoo-store/",
    "license": "OPL-1",
    "images": ["static/description/banner.png"],
    "depends": ["ev_charging", "hr_expense"],
    "data": [
        "security/ir.model.access.csv",
        "data/ev_charging_hr_expense_data.xml",
        "wizard/ev_home_charge_declare_views.xml",
        "views/hr_expense_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
