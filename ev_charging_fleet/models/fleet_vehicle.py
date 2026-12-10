from odoo import fields, models


class FleetVehicle(models.Model):
    """Charge card of a company car."""
    _inherit = "fleet.vehicle"

    ev_card_rfid = fields.Char("Charge Card RFID", copy=False, tracking=True)

    _ev_card_rfid_unique = models.UniqueIndex(
        "(ev_card_rfid) WHERE ev_card_rfid IS NOT NULL",
        "This charge card is already registered on another vehicle.",
    )

    def _get_ev_driver_user(self):
        """Return the user driving this car, through the employee or the partner."""
        self.ensure_one()
        return self.driver_employee_id.user_id or self.driver_id.user_ids[:1]
