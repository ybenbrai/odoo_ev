from odoo import fields, models


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    ev_charge_card_rfid = fields.Char("Modalizy card RFID", copy=False, index=True, tracking=True)
