import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

ACTIVE_STATES = ("waiting", "called", "charging")
DEFAULT_SESSION_MINUTES = 90


class EvChargeQueue(models.Model):
    """A person's place in the queue of a work location, and later their charging session.

    Entries are never edited by employees directly: they go through ``action_join`` and
    ``action_leave``. Finished entries keep the session history used by the reporting.
    """
    _name = "ev.charge.queue"
    _description = "Charging Queue Entry"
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
    started_at = fields.Datetime("Charging Started")
    ended_at = fields.Datetime("Charging Ended")
    energy_kwh = fields.Float("Energy (kWh)", digits=(16, 2))
    energy_estimated = fields.Boolean(
        help="The charger has no meter: the energy is estimated from its power and the charging time.",
    )
    price_per_kwh = fields.Float("Price per kWh", digits=(16, 4))
    currency_id = fields.Many2one(related="company_id.currency_id")
    cost = fields.Monetary(compute="_compute_cost", store=True)
    billing_policy = fields.Selection(
        [("company", "The company pays")],
        string="Paid By",
        readonly=True,
        help="Who pays this session, as set on the company when it ended. "
        "Changing the policy later does not bill past sessions again.",
    )
    distance_km = fields.Float(
        "Electric Distance (km)", compute="_compute_co2", store=True, digits=(16, 0),
        help="Distance the charged energy covers, from the company's average consumption.",
    )
    co2_avoided_kg = fields.Float(
        "CO2 Avoided (kg)", compute="_compute_co2", store=True, digits=(16, 1),
        help="Emissions of a fuel car over the same distance, minus the emissions of the electricity. "
        "Computed with the company factors when the session ends.",
    )
    wait_minutes = fields.Integer("Wait (min)", compute="_compute_minutes", store=True, aggregator="avg")
    duration_minutes = fields.Integer("Duration (min)", compute="_compute_minutes", store=True, aggregator="avg")
    position = fields.Integer(compute="_compute_position")
    is_mine = fields.Boolean(compute="_compute_is_mine")

    def init(self):
        super().init()
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS ev_charge_queue_one_open_entry_per_location
            ON ev_charge_queue (user_id, location_id) WHERE state IN ('waiting', 'called', 'charging')
        """)

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if vals.get("state") == "charging":
                vals.setdefault("started_at", now)
            if vals.get("state") == "done" and "billing_policy" not in vals and vals.get("location_id"):
                location = self.env["hr.work.location"].browse(vals["location_id"])
                vals["billing_policy"] = location.company_id.ev_billing_policy
        self.env["ev.charger"]._notify_refresh()
        return super().create(vals_list)

    def write(self, vals):
        self.env["ev.charger"]._notify_refresh()
        now = fields.Datetime.now()
        if vals.get("state") == "charging":
            res = True
            for entry in self:
                res &= super(EvChargeQueue, entry).write({**vals, "started_at": entry.started_at or now})
            return res
        if vals.get("state") == "done":
            vals = {**vals, "ended_at": vals.get("ended_at") or now}
            if "billing_policy" not in vals:
                res = True
                for company, entries in self.grouped("company_id").items():
                    res &= super(EvChargeQueue, entries).write({**vals, "billing_policy": company.ev_billing_policy})
                return res
        return super().write(vals)

    @api.depends("queued_at", "started_at", "ended_at")
    def _compute_minutes(self):
        for entry in self:
            start = entry.started_at
            entry.wait_minutes = int((start - entry.queued_at).total_seconds() // 60) if start else 0
            entry.duration_minutes = (
                int((entry.ended_at - start).total_seconds() // 60) if start and entry.ended_at else 0
            )

    @api.depends("energy_kwh", "price_per_kwh")
    def _compute_cost(self):
        for entry in self:
            entry.cost = entry.currency_id.round(entry.energy_kwh * entry.price_per_kwh) if entry.currency_id else 0.0

    @api.depends("energy_kwh")
    def _compute_co2(self):
        for entry in self:
            company = entry.company_id or self.env.company
            consumption = company.ev_consumption_kwh_100km
            entry.distance_km = entry.energy_kwh * 100 / consumption if consumption > 0 else 0.0
            entry.co2_avoided_kg = (
                entry.distance_km * company.ev_co2_fossil_g_km - entry.energy_kwh * company.ev_co2_grid_g_kwh
            ) / 1000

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
    def _demo_apply_prices(self):
        """Price the finished demo sessions like real ones, at their location price."""
        for entry in self.search([("state", "=", "done"), ("price_per_kwh", "=", 0)]):
            entry.price_per_kwh = entry.location_id._ev_get_price_per_kwh()

    @api.model
    def _next_waiting(self, location):
        """Return the first waiting entry of ``location``."""
        return self.search([("state", "=", "waiting"), ("location_id", "=", location.id)], limit=1)

    @api.model
    def _get_default_location(self):
        """Return the user's work location if it has chargers, or the only location that has some."""
        locations = self.env.user._ev_get_allowed_locations()
        if self.env.user.work_location_id in locations:
            return self.env.user.work_location_id
        return locations if len(locations) == 1 else self.env["hr.work.location"]

    @api.model
    def action_join(self, location_id=False):
        """Join the queue of ``location_id`` (default: the user's location).

        Returns the location picker when the location cannot be guessed.
        """
        user = self.env.user
        open_entries = self.search([("user_id", "=", user.id), ("state", "in", ACTIVE_STATES)])
        if "charging" in open_entries.mapped("state") or self.env["ev.charger"].sudo().search_count(
            [("user_id", "=", user.id)],
        ):
            raise UserError(self.env._("You are already charging."))
        if len(open_entries) >= max(self.env.company.ev_max_queues, 1):
            raise UserError(self.env._("You are already in a queue."))
        if location_id:
            location = self.env["hr.work.location"].browse(location_id).exists()
        else:
            location = self._get_default_location()
            if not location:
                return {
                    "type": "ir.actions.act_window",
                    "name": self.env._("Join the Queue"),
                    "res_model": "ev.charge.queue.join",
                    "view_mode": "form",
                    "target": "new",
                }
        if (
            not location
            or location.company_id not in self.env.companies
            or not self.env["ev.charger"].search_count([("location_id", "=", location.id)])
        ):
            raise UserError(self.env._("There is no EV charger queue at this location."))
        if location in open_entries.location_id:
            raise UserError(self.env._("You are already in the queue of %s.", location.name))
        if not user._ev_can_charge_at(location):
            raise UserError(self.env._("You are not allowed to charge at %s.", location.name))
        entry = self.sudo().create({"user_id": self.env.uid, "location_id": location.id}).sudo(False)
        self.env["ev.charger"].sudo()._dispatch()
        if entry.state == "waiting":
            self.env["ev.charger"].sudo()._notify_location(
                location,
                self.env._("%(user)s joined the queue (position %(position)s).",
                           user=self.env.user.name, position=entry.position),
            )
        return entry._get_join_notification()

    def _get_join_notification(self):
        """Confirm the join with a notification, then show the chargers when coming from the menu."""
        self.ensure_one()
        if self.state == "called":
            title = self.env._("It's your turn!")
            message = self.env._(
                "Go to %(charger)s, you have %(minutes)s min to plug in.",
                charger=self.charger_id.display_name,
                minutes=self.env["ev.charger"]._get_claim_timeout(),
            )
            if self.charger_id.sudo()._has_other_free_charger():
                message = self.env._(
                    "Go to %(charger)s or any other free charger at %(location)s, you have %(minutes)s min to plug in.",
                    charger=self.charger_id.display_name,
                    location=self.location_id.name,
                    minutes=self.env["ev.charger"]._get_claim_timeout(),
                )
        else:
            title = self.env._("You're in the queue")
            message = self.env._(
                "#%(position)s at %(location)s, about %(minutes)s min wait. We'll notify you when it's your turn.",
                position=self.position,
                location=self.location_id.name,
                minutes=self._estimate_wait_minutes(self),
            )
        if self.env.context.get("ev_open_chargers"):
            next_action = self.env["ir.actions.act_window"]._for_xml_id("ev_charging.ev_charger_action")
        else:
            next_action = {"type": "ir.actions.act_window_close"}
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "success", "title": title, "message": message, "next": next_action},
        }

    def action_leave(self):
        """Leave the queue; a pending reservation goes to the next person."""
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

    # ------------------------------------------------------------
    # MY STATUS (banner)
    # ------------------------------------------------------------

    @api.model
    def _get_average_session_minutes(self, location):
        done = self.sudo().search(
            [("location_id", "=", location.id), ("state", "=", "done"), ("duration_minutes", ">", 0)],
            order="ended_at desc",
            limit=30,
        )
        return sum(done.mapped("duration_minutes")) / len(done) if done else DEFAULT_SESSION_MINUTES

    @api.model
    def _estimate_wait_minutes(self, entry):
        """Estimate the wait of ``entry`` from the running sessions and the average duration."""
        chargers = self.env["ev.charger"].sudo().search([("location_id", "=", entry.location_id.id)])
        if not chargers:
            return 0
        average = self._get_average_session_minutes(entry.location_id)
        now = fields.Datetime.now()
        remaining = sorted(
            max(average - (now - charger.session_start).total_seconds() / 60, 5)
            if charger.state in ("charging", "full") and charger.session_start
            else 0
            for charger in chargers
        )
        rounds, slot = divmod(entry.position - 1, len(remaining))
        return math.ceil(remaining[slot] + rounds * average)

    @api.model
    def get_my_status(self):
        """Return the current user's situation for the status banner."""
        user = self.env.user
        charger = self.env["ev.charger"].search([("user_id", "=", user.id)], limit=1)
        if charger:
            return {
                "type": "charging",
                "charger": charger.display_name,
                "location": charger.location_id.name,
                "session_start": fields.Datetime.to_string(charger.session_start) if charger.session_start else "",
                "full": charger.state == "full",
            }
        entries = self.search([("user_id", "=", user.id), ("state", "in", ("waiting", "called"))])
        entry = entries.filtered(lambda e: e.state == "called")[:1] or entries.sorted("position")[:1]
        if entry.state == "called":
            return {
                "type": "called",
                "charger": entry.charger_id.display_name,
                "location": entry.location_id.name,
                "expire_at": fields.Datetime.to_string(entry.expire_at),
                "any_free": entry.charger_id.sudo()._has_other_free_charger(),
                "entry_id": entry.id,
            }
        if entry:
            return {
                "type": "waiting",
                "position": entry.position,
                "location": entry.location_id.name,
                "wait_minutes": self._estimate_wait_minutes(entry),
                "entry_id": entry.id,
                "other_queues": len(entries) - 1,
            }
        watched = self.env["hr.work.location"].sudo().search([("ev_watcher_ids", "in", user.id)], limit=1)
        if watched:
            return {"type": "watching", "location": watched.name}
        return {"type": "none"}

    @api.model
    def action_stop_watching(self):
        """Stop being pinged when a charger frees up."""
        locations = self.env["hr.work.location"].sudo().search([("ev_watcher_ids", "in", self.env.uid)])
        locations.write({"ev_watcher_ids": [(3, self.env.uid)]})
        self.env["ev.charger"]._notify_refresh()
