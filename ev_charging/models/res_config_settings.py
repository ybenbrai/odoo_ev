from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_claim_timeout = fields.Integer(
        "Minutes to Plug In", default=10, config_parameter="ev_charging.claim_timeout")
    ev_leaving_delay = fields.Integer(
        "Leaving Delay (min)", default=2, config_parameter="ev_charging.leaving_delay")
    ev_full_reminder = fields.Integer(
        "Car Full Reminder (min)", default=15, config_parameter="ev_charging.full_reminder")

    @api.constrains("ev_claim_timeout", "ev_full_reminder", "ev_leaving_delay")
    def _check_ev_minutes(self):
        for settings in self:
            if min(settings.ev_claim_timeout, settings.ev_full_reminder, settings.ev_leaving_delay) < 1:
                raise ValidationError(self.env._("EV charging delays must be at least 1 minute."))
