from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_invoice_product_id = fields.Many2one(related="company_id.ev_invoice_product_id", readonly=False)
    ev_invoice_monthly = fields.Boolean(related="company_id.ev_invoice_monthly", readonly=False)
