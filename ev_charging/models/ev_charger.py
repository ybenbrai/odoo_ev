import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

MANAGER_GROUP = "ev_charging.ev_charging_group_manager"


class EvCharger(models.Model):
    """A physical EV charger at a work location.

    The ``state`` follows the driver's journey: ``free`` -> ``reserved`` (the next person in the
    queue was called) -> ``charging`` -> ``full`` (the car stopped drawing power) -> ``free``.
    Providers (see ``_fetch_session``) keep the state in sync with the real hardware; manual
    chargers rely on the buttons.
    """
    _name = "ev.charger"
    _inherit = ["mail.thread"]
    _description = "EV Charger"
    _order = "location_id, zone, sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    location_id = fields.Many2one("hr.work.location", required=True, index=True)
    zone = fields.Char(help="Charging area within the work location, e.g. P-1. Shown in every ping.")
    power_kw = fields.Float(
        "Charging Power (kW)",
        digits=(16, 1),
        help="Nominal power of the charger. For chargers without a meter, the energy of a session "
        "is estimated from this power and the charging time.",
    )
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
        tracking=True,
    )
    out_of_order = fields.Boolean(
        readonly=True, tracking=True,
        help="A problem was reported: nobody is called to this charger until it is back in service.",
    )
    user_id = fields.Many2one("res.users", string="Used By", readonly=True, tracking=True)
    reserved_entry_id = fields.Many2one(
        "ev.charge.queue",
        string="Reserved For",
        readonly=True,
        tracking=True,
        help="Person whose turn it is on this charger; they must plug in before the reservation ends.",
    )
    reserved_user_id = fields.Many2one(related="reserved_entry_id.user_id", string="Reserved User")
    reserved_until = fields.Datetime(related="reserved_entry_id.expire_at")
    session_start = fields.Datetime(readonly=True)
    session_rfid = fields.Char("Session RFID", readonly=True, groups=MANAGER_GROUP)
    start_reading = fields.Float(readonly=True)
    current_reading = fields.Float(readonly=True)
    energy_kwh = fields.Float("Energy (kWh)", compute="_compute_energy_kwh", digits=(16, 2))
    full_since = fields.Datetime()
    full_reminded = fields.Boolean()
    leaving_at = fields.Datetime(
        "Leaving At",
        readonly=True,
        tracking=True,
        help="The driver announced they leave; the charger is released then.",
    )
    leaving_reminded = fields.Boolean()
    last_sync = fields.Datetime(readonly=True)
    booking_ids = fields.One2many("ev.charger.booking", "charger_id", string="Bookings")
    booking_count = fields.Integer(compute="_compute_booking_count")
    is_mine = fields.Boolean(compute="_compute_is_mine")
    is_reserved_for_me = fields.Boolean(compute="_compute_is_mine")
    qr_url = fields.Char("QR Code URL", compute="_compute_qr_url")
    map_position_x = fields.Float("Map Position X", help="Horizontal position on the location map, in % of its width.")
    map_position_y = fields.Float("Map Position Y", help="Vertical position on the location map, in % of its height.")

    @api.depends("name", "zone")
    def _compute_display_name(self):
        for charger in self:
            charger.display_name = f"{charger.zone} - {charger.name}" if charger.zone else charger.name

    def _compute_booking_count(self):
        counts = dict(self.env["ev.charger.booking"].sudo()._read_group(
            [("charger_id", "in", self.ids), ("state", "=", "booked"), ("end_at", ">", fields.Datetime.now())],
            ["charger_id"], ["__count"],
        ))
        for charger in self:
            charger.booking_count = counts.get(charger, 0)

    def action_view_bookings(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("ev_charging.ev_charger_booking_action")
        action["domain"] = [("charger_id", "=", self.id)]
        action["context"] = {"default_charger_id": self.id}
        return action

    @api.depends("start_reading", "current_reading")
    def _compute_energy_kwh(self):
        for charger in self:
            charger.energy_kwh = (
                max(charger.current_reading - charger.start_reading, 0.0) if charger.current_reading else 0.0
            )

    @api.depends_context("uid")
    @api.depends("user_id", "reserved_entry_id")
    def _compute_is_mine(self):
        for charger in self:
            charger.is_mine = charger.user_id == self.env.user
            charger.is_reserved_for_me = charger.reserved_entry_id.user_id == self.env.user

    def _compute_qr_url(self):
        for charger in self:
            charger.qr_url = f"{charger.get_base_url()}/odoo/ev-chargers/{charger.id}" if charger.id else False

    # ------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        self._notify_refresh()
        chargers = super().create(vals_list)
        self._update_cron()
        return chargers

    def write(self, vals):
        if vals.get("active") is False:
            self.filtered("active").sudo()._reset()
        res = super().write(vals)
        if vals.get("active") is False:
            self.env["ev.charger"].sudo()._dispatch()
        if "active" in vals:
            self._update_cron()
        if set(vals) - {"last_sync"}:
            self._notify_refresh()
        return res

    def unlink(self):
        res = super().unlink()
        self._update_cron()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_reset_queue(self):
        self.sudo()._reset()

    # ------------------------------------------------------------
    # ACTIONS
    # ------------------------------------------------------------

    def action_join_queue(self):
        """Join the queue of this charger's location."""
        self.ensure_one()
        return self.env["ev.charge.queue"].action_join(self.location_id.id)

    def action_start_charging(self):
        """Mark the charger as used by the current user (or the reserved one, for managers).

        On a session started by an unknown card, this claims it and learns the card.
        """
        self.ensure_one()
        user = self.env.user
        is_manager = user.has_group(MANAGER_GROUP)
        if not is_manager and not user._ev_can_charge_at(self.location_id):
            raise UserError(self.env._("You are not allowed to charge at %s.", self.location_id.name))
        if self.state in ("charging", "full"):
            if self.is_mine:
                self.sudo()._learn_card(user)
                return
            if self.user_id:
                raise UserError(self.env._(
                    "%(charger)s is already used by %(user)s.", charger=self.display_name, user=self.user_id.name,
                ))
            self._check_not_charging_elsewhere(user)
            self.sudo()._claim(user)
            return
        if self.out_of_order and self.state == "free":
            raise UserError(self.env._("%s is out of order.", self.display_name))
        if self.state == "reserved" and not self.is_reserved_for_me:
            if not is_manager:
                raise UserError(self.env._(
                    "%(charger)s is reserved for %(user)s.", charger=self.display_name, user=self.reserved_user_id.name,
                ))
            user = self.reserved_user_id
        self._check_not_charging_elsewhere(user)
        self.sudo()._start_session(user, {"start": fields.Datetime.now()})

    def action_leaving_soon(self):
        """Announce that the driver leaves; the charger is released after the leaving delay."""
        self.ensure_one()
        self._check_is_mine()
        delay = self._get_leaving_delay()
        self.sudo().write({
            "leaving_at": fields.Datetime.now() + timedelta(minutes=delay),
            "leaving_reminded": False,
        })
        next_entry = self.env["ev.charge.queue"].sudo()._next_waiting(self.location_id)
        if next_entry:
            body = self.env._(
                "%(user)s is leaving %(charger)s in %(minutes)s min, get ready %(mention)s!",
                user=self.env.user.name,
                charger=self.display_name,
                minutes=delay,
                mention=self._get_mention(next_entry.user_id),
            )
        else:
            body = self.env._(
                "%(user)s is leaving %(charger)s in %(minutes)s min, nobody is waiting.",
                user=self.env.user.name,
                charger=self.display_name,
                minutes=delay,
            )
        self.sudo()._notify_location(self.location_id, body, next_entry.user_id)

    def action_notify_when_free(self):
        """Ask to be pinged when a charger of this location frees up, without queueing."""
        self.ensure_one()
        if not self.env.user._ev_can_charge_at(self.location_id):
            raise UserError(self.env._("You are not allowed to charge at %s.", self.location_id.name))
        free = self.search([("location_id", "=", self.location_id.id), *self._get_free_domain()], limit=1)
        if free:
            raise UserError(self.env._("%s is free right now, go for it!", free.display_name))
        self.location_id.sudo().ev_watcher_ids = [(4, self.env.uid)]
        self._notify_refresh()

    def action_release(self):
        """The driver unplugged: free the charger and call the next person."""
        self.ensure_one()
        self._check_is_mine()
        self.sudo()._reset()
        self.env["ev.charger"].sudo()._dispatch()

    def action_report_problem(self):
        """Open the wizard to report a problem on this charger."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Report a Problem"),
            "res_model": "ev.charger.problem",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charger_id": self.id},
        }

    def action_back_in_service(self):
        """The problem is solved: the charger takes part in the queue again (managers only)."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._("Only Charging administrators can put a charger back in service."))
        self._set_back_in_service()

    def _set_back_in_service(self):
        chargers = self.filtered("out_of_order")
        chargers.sudo().out_of_order = False
        for charger in chargers:
            charger.sudo().message_post(body=self.env._("%s is back in service.", charger.display_name))
        self.env["ev.charger"].sudo()._dispatch()

    def _report_problem(self, description):
        """Take the charger out of the queue and tell the Charging administrators what is wrong."""
        self.ensure_one()
        charger = self.sudo()
        charger.out_of_order = True
        body = Markup("%s<br/>%s") % (
            self.env._("%(user)s reported a problem on %(charger)s:", user=self.env.user.name, charger=self.display_name),
            description,
        )
        charger.message_post(body=body, author_id=self.env.user.partner_id.id)
        managers = self.env.ref(MANAGER_GROUP).sudo().all_user_ids.filtered(lambda user: not user.share)
        if managers:
            charger.message_notify(
                partner_ids=managers.partner_id.ids,
                body=body,
                subject=self.env._("Charging: problem on %s", self.display_name),
            )
        if charger.state == "reserved":
            charger._reset()
            self.env["ev.charger"].sudo()._dispatch()

    @api.model
    def _get_free_domain(self):
        """Return the domain of chargers the queue can send people to: free, working and not booked soon."""
        held = self.env["ev.charger.booking"]._get_held_chargers()
        return [("state", "=", "free"), ("out_of_order", "=", False), ("id", "not in", held.ids)]

    def action_sync_now(self):
        """Run the provider sync immediately (managers only)."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._("Only Charging administrators can sync chargers."))
        self.env["ev.charger"].sudo()._cron_sync()

    def _check_is_mine(self):
        if not self.is_mine and not self.env.user.has_group(MANAGER_GROUP):
            raise UserError(self.env._("You are not the one using %s.", self.display_name))

    def _check_not_charging_elsewhere(self, user):
        """Prevent one person from using two chargers."""
        other = self.sudo().search([("user_id", "=", user.id), ("id", "!=", self.id)], limit=1)
        if other:
            raise UserError(self.env._(
                "%(user)s is already using %(charger)s.", user=user.name, charger=other.display_name,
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
        return entries

    def _has_other_free_charger(self):
        """Tell whether another charger of this location is free, so the called person may use it instead."""
        self.ensure_one()
        return bool(self.search_count(
            [("location_id", "=", self.location_id.id), *self._get_free_domain(), ("id", "!=", self.id)],
            limit=1,
        ))

    def _release_other_entries(self, user):
        """Once ``user`` charges here, give up their places in the queues of other locations."""
        self.ensure_one()
        others = self.env["ev.charge.queue"].search([
            ("user_id", "=", user.id),
            ("location_id", "!=", self.location_id.id),
            ("state", "in", ("waiting", "called")),
        ])
        if not others:
            return
        reserved = self.search([("reserved_entry_id", "in", others.ids)])
        others.write({"state": "cancelled"})
        reserved.write({"state": "free", "reserved_entry_id": False})
        if reserved:
            self._dispatch()

    def _start_session(self, user, session, extra_vals=None):
        """Put the charger in ``charging`` for ``user`` and close the matching queue entry.

        If someone else than the called person plugged in, the called person goes back to the
        top of the queue.
        """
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
                    charger=self.display_name,
                    user=user.name,
                    mention=self._get_mention(entry.user_id),
                ),
                entry.user_id,
            )
            entry = self.env["ev.charge.queue"]
        if entry:
            entry.write({"state": "charging", "charger_id": self.id})
        elif user and not self._take_user_entries(user):
            self.env["ev.charge.queue"].create({
                "user_id": user.id,
                "location_id": self.location_id.id,
                "charger_id": self.id,
                "state": "charging",
            })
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
        if user:
            self._release_other_entries(user)

    def _claim(self, user):
        """Attach a session without known driver to ``user`` and learn the card used."""
        self.ensure_one()
        if not self._take_user_entries(user):
            self.env["ev.charge.queue"].create({
                "user_id": user.id,
                "location_id": self.location_id.id,
                "charger_id": self.id,
                "state": "charging",
            })
        self.user_id = user
        self._release_other_entries(user)
        self._learn_card(user)

    def _end_session_vals(self):
        return {
            "leaving_at": False,
            "leaving_reminded": False,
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
        """Close the running session: the queue entry is ``done`` and the charger ``free``."""
        now = fields.Datetime.now()
        for charger in self:
            entries = self.env["ev.charge.queue"].search([("charger_id", "=", charger.id), ("state", "=", "charging")])
            for entry in entries:
                entry.write({
                    "state": "done",
                    "ended_at": now,
                    "price_per_kwh": charger.location_id._ev_get_price_per_kwh(),
                    **charger._get_session_energy(entry.started_at, now),
                })
        self.write(self._end_session_vals())

    def _get_session_energy(self, start, end):
        """Return the energy of the session ending now: measured, or estimated from the charger power."""
        self.ensure_one()
        if self.energy_kwh or not self.power_kw or not start:
            return {"energy_kwh": self.energy_kwh, "energy_estimated": False}
        hours = max((end - start).total_seconds(), 0) / 3600
        return {"energy_kwh": round(self.power_kw * hours, 2), "energy_estimated": True}

    def _reset(self):
        """End any session and give a pending reservation back to the queue, keeping its place."""
        self.reserved_entry_id.filtered(lambda e: e.state == "called").write(
            {"state": "waiting", "charger_id": False, "called_at": False, "expire_at": False},
        )
        self._end_session()

    def _apply_session(self, session):
        """Update the charger from a provider session (see ``_fetch_session``)."""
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
            changes = {name: value for name, value in self._session_vals(session).items() if self[name] != value}
            if changes:
                self.write(changes)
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
                        charger=self.display_name,
                        energy=self.energy_kwh,
                    ),
                    self.user_id,
                )

    @api.model
    def _get_leaving_delay(self):
        """Minutes between 'I'm leaving soon' and the automatic release."""
        return max(int(self.env["ir.config_parameter"].sudo().get_param("ev_charging.leaving_delay", 2) or 0), 0) or 2

    @api.model
    def _release_leaving(self):
        """Free chargers whose driver announced they leave, once the announced time is over.

        Synced chargers are only freed by their provider: if the car is still plugged in,
        the driver is reminded once to unplug it.
        """
        chargers = self.search([
            ("state", "in", ("charging", "full")),
            ("leaving_at", "!=", False),
            ("leaving_at", "<=", fields.Datetime.now()),
        ])
        manual = chargers.filtered(lambda c: c.provider == "manual")
        manual._end_session()
        for charger in (chargers - manual).filtered(lambda c: not c.leaving_reminded and c.user_id):
            charger._notify_location(
                charger.location_id,
                self.env._(
                    "%(mention)s your car is still plugged in on %(charger)s, please unplug it, someone may be waiting.",
                    mention=self._get_mention(charger.user_id),
                    charger=charger.display_name,
                ),
                charger.user_id,
            )
            charger.leaving_reminded = True

    @api.model
    def _get_claim_timeout(self):
        """Minutes the called person has to plug in."""
        return max(int(self.env["ir.config_parameter"].sudo().get_param("ev_charging.claim_timeout", 10) or 0), 0) or 10

    @api.model
    def _dispatch(self):
        """Call the first waiting person of each location for every free charger.

        Locations with a free charger and nobody waiting ping their watchers instead.
        """
        self.env["ev.charger.booking"]._process()
        Queue = self.env["ev.charge.queue"]
        timeout = self._get_claim_timeout()
        idle_locations = self.env["hr.work.location"]
        for charger in self.search(self._get_free_domain()):
            entry = Queue._next_waiting(charger.location_id)
            if not entry:
                idle_locations |= charger.location_id
                continue
            now = fields.Datetime.now()
            entry.write({
                "state": "called",
                "charger_id": charger.id,
                "called_at": now,
                "expire_at": now + timedelta(minutes=timeout),
            })
            charger.write({"state": "reserved", "reserved_entry_id": entry.id})
            message = self.env._(
                "%(mention)s you can go charge on %(charger)s! You have %(minutes)s min to plug in.",
                mention=self._get_mention(entry.user_id),
                charger=charger.display_name,
                minutes=timeout,
            )
            if charger._has_other_free_charger():
                message = self.env._(
                    "%(mention)s you can go charge on %(charger)s, or any other free charger at %(location)s! "
                    "You have %(minutes)s min to plug in.",
                    mention=self._get_mention(entry.user_id),
                    charger=charger.display_name,
                    location=charger.location_id.name,
                    minutes=timeout,
                )
            charger._notify_location(charger.location_id, message, entry.user_id)
        for location in idle_locations.filtered("ev_watcher_ids"):
            watchers = location.ev_watcher_ids
            self._notify_location(
                location,
                self.env._(
                    "%(mentions)s a charger is free at %(location)s!",
                    mentions=Markup(" ").join(self._get_mention(user) for user in watchers),
                    location=location.name,
                ),
                watchers,
            )
            location.ev_watcher_ids = [(5, 0, 0)]

    @api.model
    def _cron_sync(self):
        """Every minute: sync providers, expire turns, remind full cars, release leavers, dispatch.

        Manual chargers dispatch on every user action, so without synced chargers, pending
        turns, announced departures or full cars there is nothing to do.
        """
        if not (
            self.search_count(
                ["|", "|", ("provider", "!=", "manual"), ("leaving_at", "!=", False), ("state", "=", "full")],
                limit=1,
            )
            or self.env["ev.charge.queue"].search_count([("state", "=", "called")], limit=1)
            or self.env["ev.charger.booking"].search_count([
                ("state", "in", ("booked", "started")),
                ("start_at", "<=", fields.Datetime.now() + timedelta(minutes=1)),
            ], limit=1)
        ):
            return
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
        self._release_leaving()
        self._dispatch()

    @api.model
    def _expire_reservations(self):
        """Give the turn to the next person when the called one did not plug in on time."""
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
        """Ask the driver to move a full car, once, when someone is waiting."""
        minutes = max(int(self.env["ir.config_parameter"].sudo().get_param("ev_charging.full_reminder", 15) or 0), 0) or 15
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
                    charger=charger.display_name,
                    minutes=minutes,
                ),
                charger.user_id,
            )
            charger.full_reminded = True

    @api.model
    def _update_cron(self):
        """Run the sync cron only while there are active chargers."""
        cron = self.env.ref("ev_charging.ir_cron_ev_charging_sync", raise_if_not_found=False)
        active = bool(self.sudo().search_count([], limit=1))
        if cron and cron.active != active:
            cron.sudo().active = active

    @api.model
    def get_map_data(self):
        """Return the locations, chargers and queues shown by the map view, in the user's access rights."""
        chargers = self.search([])
        can_move = self.env.user.has_group(MANAGER_GROUP)
        entries = self.env["ev.charge.queue"].search([
            ("location_id", "in", chargers.location_id.ids),
            ("state", "in", ("waiting", "called")),
        ]).grouped("location_id")
        return [
            {
                "id": location.id,
                "name": location.name,
                "image_unique": location.ev_map_image and str(location.sudo().write_date.timestamp()),
                "can_move": can_move,
                "can_edit_plan": location.has_access("write"),
                "counts": {
                    **{
                        state: len(location_chargers.filtered(lambda charger, state=state: charger.state == state))
                        for state in ("reserved", "charging", "full")
                    },
                    "free": len(location_chargers.filtered(lambda c: c.state == "free" and not c.out_of_order)),
                    "out_of_order": len(location_chargers.filtered("out_of_order")),
                },
                "queue": [
                    {"user_id": entry.user_id.id, "name": entry.user_id.name, "state": entry.state}
                    for entry in entries.get(location, self.env["ev.charge.queue"]).sorted(
                        lambda entry: (entry.state != "called", entry.queued_at, entry.id),
                    )
                ],
                "chargers": location_chargers._get_map_charger_data(),
            }
            for location, location_chargers in chargers.grouped("location_id").items()
        ]

    def _get_map_charger_data(self):
        """Return what the map shows of each charger."""
        return [
            {
                "id": charger.id,
                "name": charger.name,
                "zone": charger.zone or "",
                "state": charger.state,
                "out_of_order": charger.out_of_order,
                "user_id": (charger.user_id or charger.reserved_user_id).id or False,
                "user": charger.user_id.name or "",
                "reserved_user": charger.reserved_user_id.name or "",
                "session_start": fields.Datetime.to_string(charger.session_start)
                if charger.state in ("charging", "full") and charger.session_start else "",
                "leaving_at": fields.Datetime.to_string(charger.leaving_at) if charger.leaving_at else "",
                "is_mine": charger.is_mine or charger.is_reserved_for_me,
                "x": charger.map_position_x,
                "y": charger.map_position_y,
            }
            for charger in self
        ]

    def _notify_refresh(self):
        """Ask open charger and queue views to reload, once per transaction."""
        if self.env.cr.precommit.data.get("ev_charging.refresh"):
            return
        self.env.cr.precommit.data["ev_charging.refresh"] = True
        self.env["bus.bus"].sudo()._sendone(self.env.ref("base.group_user"), "ev_charging/refresh", {})

    @api.model
    def _get_mention(self, user):
        """Return a Discuss @mention of ``user``."""
        return Markup('<a href="#" data-oe-model="res.partner" data-oe-id="%s" class="o_mail_redirect">@%s</a>') % (
            user.partner_id.id,
            user.name,
        )

    @api.model
    def _notify_location(self, location, body, users=None):
        """Log ``body`` in the chatter of the charger concerned and notify ``users`` personally.

        The personal notice goes through the charger, so each person gets it the way they chose in
        their preferences: by email or in Odoo.
        """
        charger = self if len(self) == 1 else (
            location.ev_charger_ids.filtered(lambda charger: charger.state == "free")[:1] or location.ev_charger_ids[:1]
        )
        if not charger:
            return
        charger.sudo().message_post(body=body, message_type="comment", subtype_xmlid="mail.mt_note")
        if not users:
            return
        charger.sudo().message_notify(
            partner_ids=users.partner_id.ids,
            body=body,
            subject=self.env._("Charging: %s", charger.display_name),
        )
