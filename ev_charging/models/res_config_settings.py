from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_claim_timeout = fields.Integer(
        "Minutes to Plug In", default=10, config_parameter="ev_charging.claim_timeout")
    ev_full_reminder = fields.Integer(
        "Car Full Reminder (min)", default=15, config_parameter="ev_charging.full_reminder")

    @api.constrains("ev_claim_timeout", "ev_full_reminder")
    def _check_ev_minutes(self):
        for settings in self:
            if settings.ev_claim_timeout < 1 or settings.ev_full_reminder < 1:
                raise ValidationError(self.env._("EV charging delays must be at least 1 minute."))
