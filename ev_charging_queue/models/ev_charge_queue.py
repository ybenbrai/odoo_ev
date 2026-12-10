from odoo import api, fields, models
from odoo.exceptions import UserError

ACTIVE_STATES = ("waiting", "called", "charging")


class EvChargeQueue(models.Model):
    _name = "ev.charge.queue"
    _description = "EV Charging Queue Entry"
    _order = "queued_at, id"
    _rec_name = "user_id"

    user_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, index=True)
    queued_at = fields.Datetime(default=fields.Datetime.now, required=True)
    state = fields.Selection(
        [("waiting", "Waiting"), ("called", "Your turn"), ("charging", "Charging"),
         ("done", "Done"), ("expired", "Missed turn"), ("cancelled", "Left queue")],
        default="waiting", required=True, index=True,
    )
    charger_id = fields.Many2one("ev.charger")
    called_at = fields.Datetime()
    expire_at = fields.Datetime("Plug in before")
    position = fields.Integer(compute="_compute_position")
    is_mine = fields.Boolean(compute="_compute_position")

    @api.depends_context("uid")
    @api.depends("state", "queued_at")
    def _compute_position(self):
        waiting = self.search([("state", "=", "waiting")]).ids
        for entry in self:
            entry.position = waiting.index(entry.id) + 1 if entry.id in waiting else 0
            entry.is_mine = entry.user_id == self.env.user

    @api.model
    def _next_waiting(self):
        return self.search([("state", "=", "waiting")], limit=1)

    @api.model
    def action_join(self):
        user = self.env.user
        if self.search_count([("user_id", "=", user.id), ("state", "in", ACTIVE_STATES)]):
            raise UserError(self.env._("You are already in the queue or charging."))
        entry = self.sudo().create({"user_id": user.id})
        position = entry.position
        self.env["ev.charger"].sudo()._dispatch()
        if entry.state == "waiting":
            self.env["ev.charger"].sudo()._notify(
                self.env._("%(who)s joined the queue (position %(pos)s).", who=user.name, pos=position))
        return self.env["ir.actions.act_window"]._for_xml_id("ev_charging_queue.action_ev_charge_queue")

    def action_leave(self):
        for entry in self:
            if not entry.is_mine and not self.env.user.has_group("base.group_system"):
                raise UserError(self.env._("You can only leave your own spot."))
            if entry.state not in ("waiting", "called"):
                raise UserError(self.env._("Only waiting or called spots can leave the queue."))
            charger = entry.charger_id
            entry.sudo().state = "cancelled"
            if charger.reserved_entry_id == entry:
                charger.sudo().write({"state": "free", "reserved_entry_id": False})
        self.env["ev.charger"].sudo()._dispatch()
