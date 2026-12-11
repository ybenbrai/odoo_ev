from odoo import api, fields, models


class EvChargeQueueJoin(models.TransientModel):
    """Pick a location when it cannot be guessed from the employee."""
    _name = "ev.charge.queue.join"
    _description = "Join an Charging Queue"

    location_id = fields.Many2one(
        "hr.work.location",
        required=True,
        domain="[('id', 'in', available_location_ids)]",
    )
    available_location_ids = fields.Many2many("hr.work.location", compute="_compute_available_location_ids")

    @api.depends("location_id")
    @api.depends_context("uid")
    def _compute_available_location_ids(self):
        locations = self.env.user._ev_get_allowed_locations()
        for wizard in self:
            wizard.available_location_ids = locations

    def action_join(self):
        self.ensure_one()
        return self.env["ev.charge.queue"].action_join(self.location_id.id)
