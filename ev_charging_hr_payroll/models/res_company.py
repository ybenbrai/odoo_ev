from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ev_billing_policy = fields.Selection(
        selection_add=[("payslip", "Deduct from the payslips")],
        ondelete={"payslip": "set default"},
    )
    ev_payroll_rule_id = fields.Many2one(
        "hr.salary.rule",
        string="Charging Deduction Rule",
        domain=[("input_usage_payslip", "=", True)],
        help="Salary rule receiving the charging cost as payslip input. "
        "It must belong to the employees' salary structure and deduct its input.",
    )
