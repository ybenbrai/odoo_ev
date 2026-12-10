from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_smappee_client_id = fields.Char("Smappee Client ID", config_parameter="ev_charging_smappee.client_id")
    ev_smappee_client_secret = fields.Char("Smappee Client Secret", config_parameter="ev_charging_smappee.client_secret")
    ev_smappee_username = fields.Char("Smappee Username", config_parameter="ev_charging_smappee.username")
    ev_smappee_password = fields.Char("Smappee Password", config_parameter="ev_charging_smappee.password")
