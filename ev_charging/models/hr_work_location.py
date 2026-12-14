from odoo import fields, models


class HrWorkLocation(models.Model):
    """Each work location has its own chargers and queue."""
    _inherit = "hr.work.location"

    ev_charger_ids = fields.One2many("ev.charger", "location_id", string="EV Chargers")
    ev_open_to_all = fields.Boolean(
        "Open to Other Employees",
        help="When charging is restricted to the employee's own work location, "
        "employees of other locations can still charge here.",
    )
    ev_map_image = fields.Image(
        "Parking Plan",
        max_width=1920,
        max_height=1920,
        help="Background of the charger map, e.g. a drawing or a photo of the parking seen from above.",
    )
    ev_price_per_kwh = fields.Float(
        "Energy Price per kWh",
        digits=(16, 4),
        help="Price of one kWh at this location. Leave empty to use the company price.",
    )
    ev_watcher_ids = fields.Many2many(
        "res.users",
        "ev_charging_location_watcher_rel",
        "location_id",
        "user_id",
        string="Notify When Free",
        copy=False,
    )

    def _ev_get_price_per_kwh(self):
        """Return the price of one kWh at this location, falling back to the company price."""
        self.ensure_one()
        location = self.sudo()
        return location.ev_price_per_kwh or location.company_id.ev_price_per_kwh
