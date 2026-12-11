from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ev_billing_policy = fields.Selection(
        selection_add=[("payslip", "Deduct from the payslips")],
        ondelete={"payslip": "set default"},
    )
    ev_payroll_input_type_id = fields.Many2one(
        "hr.payslip.input.type",
        string="Charging Deduction Input",
        help="Payslip input receiving the charging cost. "
        "A salary rule of the employees' structure must deduct this input.",
    )
