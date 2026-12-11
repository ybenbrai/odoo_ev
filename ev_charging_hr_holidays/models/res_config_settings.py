from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_skip_absent = fields.Boolean(related="company_id.ev_skip_absent", readonly=False)
