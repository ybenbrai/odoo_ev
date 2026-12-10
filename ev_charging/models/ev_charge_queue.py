from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

ACTIVE_STATES = ("waiting", "called", "charging")


class EvChargeQueue(models.Model):
    _name = "ev.charge.queue"
    _description = "EV Charging Queue Entry"
    _order = "queued_at, id"
    _rec_name = "user_id"

    user_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, index=True)
    location_id = fields.Many2one("hr.work.location", required=True, index=True)
    company_id = fields.Many2one(related="location_id.company_id", store=True, index=True)
    queued_at = fields.Datetime(default=fields.Datetime.now, required=True)
    state = fields.Selection(
        [
            ("waiting", "Waiting"),
            ("called", "Your Turn"),
            ("charging", "Charging"),
            ("done", "Done"),
            ("expired", "Missed Turn"),
            ("cancelled", "Left Queue"),
        ],
        default="waiting", required=True, index=True,
    )
    charger_id = fields.Many2one("ev.charger", index="btree_not_null")
    called_at = fields.Datetime()
    expire_at = fields.Datetime("Plug In Before")
    position = fields.Integer(compute="_compute_position")
    is_mine = fields.Boolean(compute="_compute_is_mine")

    @api.depends("state", "queued_at", "location_id")
    def _compute_position(self):
        waiting = self.sudo().search([("state", "=", "waiting"), ("location_id", "in", self.location_id.ids)])
        ids_by_location = {}
        for waiting_entry in waiting:
            ids_by_location.setdefault(waiting_entry.location_id.id, []).append(waiting_entry.id)
        for entry in self:
            location_ids = ids_by_location.get(entry.location_id.id, [])
            entry.position = location_ids.index(entry.id) + 1 if entry.id in location_ids else 0

    @api.depends_context("uid")
    @api.depends("user_id")
    def _compute_is_mine(self):
        for entry in self:
            entry.is_mine = entry.user_id == self.env.user

    @api.model
    def _next_waiting(self, location):
        return self.search([("state", "=", "waiting"), ("location_id", "=", location.id)], limit=1)

    @api.model
    def _get_default_location(self):
        chargers = self.env["ev.charger"].search([])
        location = self.env.user.work_location_id
        if location in chargers.location_id:
            return location
        if len(chargers.location_id) == 1:
            return chargers.location_id
        raise UserError(self.env._("Use 'Join queue' on a charger of your location."))

    @api.model
    def action_join(self, location_id=False):
        if location_id:
            location = self.env["hr.work.location"].browse(location_id).exists()
        else:
            location = self._get_default_location()
        if (
            not location
            or location.company_id not in self.env.companies
            or not self.env["ev.charger"].search_count([("location_id", "=", location.id)])
        ):
            raise UserError(self.env._("There is no EV charger queue at this location."))
        if self.search_count([("user_id", "=", self.env.uid), ("state", "in", ACTIVE_STATES)]) or self.env[
            "ev.charger"
        ].sudo().search_count([("user_id", "=", self.env.uid)]):
            raise UserError(self.env._("You are already in a queue or charging."))
        entry = self.sudo().create({"user_id": self.env.uid, "location_id": location.id}).sudo(False)
        self.env["ev.charger"].sudo()._dispatch()
        if entry.state == "waiting":
            self.env["ev.charger"].sudo()._notify_location(
                location,
                self.env._("%(user)s joined the queue (position %(position)s).",
                           user=self.env.user.name, position=entry.position),
            )
        return self.env["ir.actions.act_window"]._for_xml_id("ev_charging.ev_charge_queue_action")

    def action_leave(self):
        if not self.env.user.has_group("ev_charging.ev_charging_group_manager") and any(
            entry.user_id != self.env.user for entry in self
        ):
            raise AccessError(self.env._("You can only leave your own place in the queue."))
        for entry in self:
            if entry.state not in ("waiting", "called"):
                raise UserError(self.env._("Only waiting or called entries can leave the queue."))
        chargers = self.sudo().charger_id.filtered(lambda c: c.reserved_entry_id in self)
        self.sudo().write({"state": "cancelled"})
        chargers.write({"state": "free", "reserved_entry_id": False})
        self.env["ev.charger"].sudo()._dispatch()
