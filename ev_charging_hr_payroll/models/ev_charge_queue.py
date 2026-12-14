from odoo import fields, models


class EvChargeQueue(models.Model):
    _inherit = "ev.charge.queue"

    billing_policy = fields.Selection(
        selection_add=[("payslip", "Deduct from the payslips")], ondelete={"payslip": "set null"},
    )
    payslip_id = fields.Many2one("hr.payslip", copy=False, index="btree_not_null", readonly=True)
