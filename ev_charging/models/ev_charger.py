import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

MANAGER_GROUP = "ev_charging.ev_charging_group_manager"


class EvCharger(models.Model):
    _name = "ev.charger"
    _description = "EV Charger"
    _order = "location_id, sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    location_id = fields.Many2one("hr.work.location", required=True, index=True)
    company_id = fields.Many2one(related="location_id.company_id", store=True, index=True)
    provider = fields.Selection(
        [("manual", "Manual")],
        default="manual",
        required=True,
        help="Manual: people use the buttons. Other providers sync the charger state automatically.",
    )
    state = fields.Selection(
        [
            ("free", "Free"),
            ("reserved", "Reserved"),
            ("charging", "Charging"),
            ("full", "Car Full"),
        ],
        default="free",
        required=True,
    )
    user_id = fields.Many2one("res.users", string="Used By")
    reserved_entry_id = fields.Many2one("ev.charge.queue", string="Reserved For")
    reserved_user_id = fields.Many2one(related="reserved_entry_id.user_id", string="Reserved User")
    reserved_until = fields.Datetime(related="reserved_entry_id.expire_at")
    session_start = fields.Datetime()
    session_rfid = fields.Char("Session RFID", groups=MANAGER_GROUP)
    start_reading = fields.Float()
    current_reading = fields.Float()
    energy_kwh = fields.Float("Energy (kWh)", compute="_compute_energy_kwh", digits=(16, 2))
    duration_display = fields.Char("Duration", compute="_compute_duration_display")
    full_since = fields.Datetime()
    full_reminded = fields.Boolean()
    last_sync = fields.Datetime()
    is_mine = fields.Boolean(compute="_compute_is_mine")
    is_reserved_for_me = fields.Boolean(compute="_compute_is_mine")

    @api.depends("start_reading", "current_reading")
    def _compute_energy_kwh(self):
        for charger in self:
            charger.energy_kwh = (
                max(charger.current_reading - charger.start_reading, 0.0) if charger.current_reading else 0.0
            )

    @api.depends("session_start", "state")
    def _compute_duration_display(self):
        now = fields.Datetime.now()
        for charger in self:
            if charger.session_start and charger.state in ("charging", "full"):
                minutes = int((now - charger.session_start).total_seconds() // 60)
                charger.duration_display = f"{minutes // 60}h{minutes % 60:02d}"
            else:
                charger.duration_display = False

    @api.depends_context("uid")
    @api.depends("user_id", "reserved_entry_id")
    def _compute_is_mine(self):
        for charger in self:
            charger.is_mine = charger.user_id == self.env.user
            charger.is_reserved_for_me = charger.reserved_entry_id.user_id == self.env.user

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    def write(self, vals):
        if vals.get("active") is False:
            self.filtered("active").sudo()._reset()
        res = super().write(vals)
        if vals.get("active") is False:
            self.env["ev.charger"].sudo()._dispatch()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_reset_queue(self):
        self.sudo()._reset()

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def action_join_queue(self):
        self.ensure_one()
        return self.env["ev.charge.queue"].action_join(self.location_id.id)

    def action_start_charging(self):
        self.ensure_one()
        user = self.env.user
        is_manager = user.has_group(MANAGER_GROUP)
        if self.state in ("charging", "full"):
            if self.user_id and not self.is_mine:
                raise UserError(self.env._(
                    "%(charger)s is already used by %(user)s.", charger=self.name, user=self.user_id.name,
                ))
            self._check_not_charging_elsewhere(user)
            self.sudo()._claim(user)
            return
        if self.state == "reserved" and not self.is_reserved_for_me:
            if not is_manager:
                raise UserError(self.env._(
                    "%(charger)s is reserved for %(user)s.", charger=self.name, user=self.reserved_user_id.name,
                ))
            user = self.reserved_user_id
        self._check_not_charging_elsewhere(user)
        self.sudo()._start_session(user, {"start": fields.Datetime.now()})

    def action_leaving_soon(self):
        self.ensure_one()
        self._check_is_mine()
        next_entry = self.env["ev.charge.queue"].sudo()._next_waiting(self.location_id)
        if next_entry:
            body = self.env._(
                "%(user)s is leaving %(charger)s in 2 min, get ready %(mention)s!",
                user=self.env.user.name,
                charger=self.name,
                mention=self._get_mention(next_entry.user_id),
            )
        else:
            body = self.env._(
                "%(user)s is leaving %(charger)s in 2 min, nobody is waiting.",
                user=self.env.user.name,
                charger=self.name,
            )
        self.sudo()._notify_location(self.location_id, body, next_entry.user_id)

    def action_release(self):
        self.ensure_one()
        self._check_is_mine()
        self.sudo()._reset()
        self.env["ev.charger"].sudo()._dispatch()

    def action_sync_now(self):
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._("Only EV Charging administrators can sync chargers."))
        self.env["ev.charger"].sudo()._cron_sync()

    def _check_is_mine(self):
        if not self.is_mine and not self.env.user.has_group(MANAGER_GROUP):
            raise UserError(self.env._("You are not the one using %s.", self.name))

    def _check_not_charging_elsewhere(self, user):
        other = self.sudo().search([("user_id", "=", user.id), ("id", "!=", self.id)], limit=1)
        if other:
            raise UserError(self.env._(
                "%(user)s is already using %(charger)s.", user=user.name, charger=other.name,
            ))

    # ------------------------------------------------------------
    # PROVIDER HOOKS
    # ------------------------------------------------------------

    def _fetch_session(self):
        """Return the active session of the charger as a dict, or None when nothing is plugged in.

        Keys: ``status`` ('charging', 'suspended' or any other value to keep the current state),
        ``rfid``, ``start`` (datetime), ``start_reading`` and ``current_reading`` (kWh).
        Override per provider.
        """
        raise NotImplementedError

    def _find_owner(self, rfid):
        """Return the user owning a charge card and extra values to write on the charger."""
        if not rfid:
            return self.env["res.users"], {}
        return self.env["res.users"].sudo().search([("ev_card_rfid", "=", rfid)], limit=1), {}

    def _learn_card(self, user):
        """Remember the RFID of the current session as the card of ``user``."""
        self.ensure_one()
        rfid = self.sudo().session_rfid
        if not rfid:
            return
        owner, extra_vals = self._find_owner(rfid)
        if not owner and not extra_vals:
            user.sudo().ev_card_rfid = rfid

    # ------------------------------------------------------------
    # BUSINESS
    # ------------------------------------------------------------

    def _session_vals(self, session):
        return {
            "session_rfid": session.get("rfid") or False,
            "start_reading": session.get("start_reading") or 0.0,
            "current_reading": session.get("current_reading") or 0.0,
        }

    def _take_user_entries(self, user):
        """Mark the user's open queue entries at this location as charging here."""
        self.ensure_one()
        entries = self.env["ev.charge.queue"].search([
            ("user_id", "=", user.id),
            ("location_id", "=", self.location_id.id),
            ("state", "in", ("waiting", "called")),
        ])
        stale = self.search([("reserved_entry_id", "in", entries.ids), ("id", "!=", self.id)])
        stale.write({"state": "free", "reserved_entry_id": False})
        entries.write({"state": "charging", "charger_id": self.id})

    def _start_session(self, user, session, extra_vals=None):
        self.ensure_one()
        entry = self.reserved_entry_id
        if entry.state != "called":
            entry = self.env["ev.charge.queue"]
        if entry and user and entry.user_id != user:
            entry.write({"state": "waiting", "charger_id": False, "called_at": False, "expire_at": False})
            self._notify_location(
                self.location_id,
                self.env._(
                    "%(charger)s was taken by %(user)s, %(mention)s you keep your place at the top.",
                    charger=self.name,
                    user=user.name,
                    mention=self._get_mention(entry.user_id),
                ),
                entry.user_id,
            )
            entry = self.env["ev.charge.queue"]
        if entry:
            entry.write({"state": "charging", "charger_id": self.id})
        elif user:
            self._take_user_entries(user)
        self.write({
            "state": "charging",
            "user_id": user.id,
            "reserved_entry_id": False,
            "session_start": session.get("start") or fields.Datetime.now(),
            "full_since": False,
            "full_reminded": False,
            **self._session_vals(session),
            **(extra_vals or {}),
        })

    def _claim(self, user):
        self.ensure_one()
        self._take_user_entries(user)
        self.user_id = user
        self._learn_card(user)

    def _end_session_vals(self):
        return {
            "state": "free",
            "user_id": False,
            "reserved_entry_id": False,
            "session_start": False,
            "session_rfid": False,
            "start_reading": 0.0,
            "current_reading": 0.0,
            "full_since": False,
            "full_reminded": False,
        }

    def _end_session(self):
        self.env["ev.charge.queue"].search(
            [("charger_id", "in", self.ids), ("state", "=", "charging")],
        ).write({"state": "done"})
        self.write(self._end_session_vals())

    def _reset(self):
        """End any session and give a pending reservation back to the queue, keeping its place."""
        self.reserved_entry_id.filtered(lambda e: e.state == "called").write(
            {"state": "waiting", "charger_id": False, "called_at": False, "expire_at": False},
        )
        self._end_session()

    def _apply_session(self, session):
        self.ensure_one()
        self.last_sync = fields.Datetime.now()
        if not session:
            if self.state in ("charging", "full"):
                self._end_session()
            return
        if self.state in ("free", "reserved"):
            user, extra_vals = self._find_owner(session.get("rfid"))
            user = user or self.reserved_entry_id.filtered(lambda e: e.state == "called").user_id
            if user and self.search_count([("user_id", "=", user.id), ("id", "!=", self.id)]):
                user = self.env["res.users"]
            self._start_session(user, session, extra_vals)
        else:
            self.write(self._session_vals(session))
        status = session.get("status")
        if status == "charging" and self.state == "full":
            self.write({"state": "charging", "full_since": False, "full_reminded": False})
        elif status == "suspended" and self.state == "charging":
            self.write({"state": "full", "full_since": fields.Datetime.now()})
            if self.user_id:
                self._notify_location(
                    self.location_id,
                    self.env._(
                        "%(mention)s your car on %(charger)s looks full (%(energy).1f kWh).",
                        mention=self._get_mention(self.user_id),
                        charger=self.name,
                        energy=self.energy_kwh,
                    ),
                    self.user_id,
                )

    @api.model
    def _get_claim_timeout(self):
        return max(self.env["ir.config_parameter"].sudo().get_int("ev_charging.claim_timeout", 10), 0) or 10

    @api.model
    def _dispatch(self):
        Queue = self.env["ev.charge.queue"]
        timeout = self._get_claim_timeout()
        for charger in self.search([("state", "=", "free")]):
            entry = Queue._next_waiting(charger.location_id)
            if not entry:
                continue
            now = fields.Datetime.now()
            entry.write({
                "state": "called",
                "charger_id": charger.id,
                "called_at": now,
                "expire_at": now + timedelta(minutes=timeout),
            })
            charger.write({"state": "reserved", "reserved_entry_id": entry.id})
            charger._notify_location(
                charger.location_id,
                self.env._(
                    "%(mention)s you can go charge on %(charger)s! You have %(minutes)s min to plug in.",
                    mention=self._get_mention(entry.user_id),
                    charger=charger.name,
                    minutes=timeout,
                ),
                entry.user_id,
            )

    @api.model
    def _cron_sync(self):
        for charger in self.search([("provider", "!=", "manual")]):
            try:
                with self.env.cr.savepoint():
                    charger._apply_session(charger._fetch_session())
            except UserError as e:
                _logger.warning("EV charger %s sync failed: %s", charger.name, e)
            except Exception:
                _logger.exception("EV charger %s sync crashed", charger.name)
        self._expire_reservations()
        self._remind_full()
        self._dispatch()

    @api.model
    def _expire_reservations(self):
        self.search([("state", "=", "reserved"), ("reserved_entry_id", "=", False)]).write({"state": "free"})
        expired = self.env["ev.charge.queue"].search([
            ("state", "=", "called"),
            ("expire_at", "<", fields.Datetime.now()),
        ])
        for entry in expired:
            charger = entry.charger_id
            entry.state = "expired"
            if charger.reserved_entry_id == entry:
                charger.write({"state": "free", "reserved_entry_id": False})
            self._notify_location(
                entry.location_id,
                self.env._("%(user)s didn't plug in on time, their turn goes to the next one.", user=entry.user_id.name),
            )

    @api.model
    def _remind_full(self):
        minutes = max(self.env["ir.config_parameter"].sudo().get_int("ev_charging.full_reminder", 15), 0) or 15
        limit = fields.Datetime.now() - timedelta(minutes=minutes)
        chargers = self.search([("state", "=", "full"), ("full_reminded", "=", False), ("full_since", "<", limit)])
        for charger in chargers:
            if not charger.user_id or not self.env["ev.charge.queue"]._next_waiting(charger.location_id):
                continue
            charger._notify_location(
                charger.location_id,
                self.env._(
                    "%(mention)s your car on %(charger)s has been full for %(minutes)s min, please move it.",
                    mention=self._get_mention(charger.user_id),
                    charger=charger.name,
                    minutes=minutes,
                ),
                charger.user_id,
            )
            charger.full_reminded = True

    @api.model
    def _get_mention(self, user):
        return Markup('<a href="#" data-oe-model="res.partner" data-oe-id="%s" class="o_mail_redirect">@%s</a>') % (
            user.partner_id.id,
            user.name,
        )

    @api.model
    def _notify_location(self, location, body, users=None):
        users = users or self.env["res.users"]
        location._ev_get_channel().message_post(
            body=body,
            partner_ids=users.partner_id.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
