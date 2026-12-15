from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_ocpp_bridge_token = fields.Char(
        "OCPP Bridge Token",
        config_parameter="ev_charging_ocpp.bridge_token",
        help="Shared secret of the OCPP bridge: set the same value in EV_CHARGING_OCPP_TOKEN where the bridge runs.",
    )
