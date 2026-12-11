from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_payroll_input_type_id = fields.Many2one(related="company_id.ev_payroll_input_type_id", readonly=False)
