from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_smappee_client_id = fields.Char("Smappee Client ID", config_parameter="ev_charging_queue.smappee_client_id")
    ev_smappee_client_secret = fields.Char("Smappee Client Secret", config_parameter="ev_charging_queue.smappee_client_secret")
    ev_smappee_username = fields.Char("Smappee Username", config_parameter="ev_charging_queue.smappee_username")
    ev_smappee_password = fields.Char("Smappee Password", config_parameter="ev_charging_queue.smappee_password")
    ev_claim_timeout = fields.Integer("Minutes to plug in", default=10, config_parameter="ev_charging_queue.claim_timeout")
    ev_full_reminder = fields.Integer("Car full reminder after (min)", default=15, config_parameter="ev_charging_queue.full_reminder")
