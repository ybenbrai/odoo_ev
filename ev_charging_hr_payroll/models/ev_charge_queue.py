from odoo import fields, models


class EvChargeQueue(models.Model):
    _inherit = "ev.charge.queue"

    payslip_id = fields.Many2one("hr.payslip", copy=False, index="btree_not_null", readonly=True)
