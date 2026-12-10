from odoo import fields, models


class EvCharger(models.Model):
    """Identify drivers from the charge card stored on their company car."""
    _inherit = "ev.charger"

    vehicle_id = fields.Many2one("fleet.vehicle", readonly=True, groups="fleet.fleet_group_user")
    vehicle_name = fields.Char("Car", readonly=True, help="Name of the session's car, for people without Fleet access.")

    def _find_owner(self, rfid):
        user, extra_vals = super()._find_owner(rfid)
        if not rfid:
            return user, extra_vals
        vehicle = self.env["fleet.vehicle"].sudo().search([("ev_card_rfid", "=", rfid)], limit=1)
        if vehicle:
            user = vehicle._get_ev_driver_user() or user
            extra_vals = {**extra_vals, "vehicle_id": vehicle.id, "vehicle_name": vehicle.display_name}
        return user, extra_vals

    def _learn_card(self, user):
        self.ensure_one()
        charger = self.sudo()
        if not charger.session_rfid or charger.vehicle_id:
            return
        owner, extra_vals = self._find_owner(charger.session_rfid)
        if owner or extra_vals:
            return
        vehicle = self.env["fleet.vehicle"].sudo().search([
            ("ev_card_rfid", "=", False),
            "|",
            ("driver_employee_id.user_id", "=", user.id),
            ("driver_id", "=", user.partner_id.id),
        ])
        if len(vehicle) == 1:
            vehicle.ev_card_rfid = charger.session_rfid
            charger.write({"vehicle_id": vehicle.id, "vehicle_name": vehicle.display_name})
        else:
            super()._learn_card(user)

    def _end_session_vals(self):
        return {**super()._end_session_vals(), "vehicle_id": False, "vehicle_name": False}
