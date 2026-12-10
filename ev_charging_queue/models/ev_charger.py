import logging
from datetime import datetime, timedelta, timezone

import requests
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

CHARGING_STATUSES = {"INITIAL", "STARTED", "CHARGING"}


class EvCharger(models.Model):
    _name = "ev.charger"
    _description = "EV Charger"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    serial_number = fields.Char(help="Smappee charging station serial number. Leave empty for manual mode.")
    state = fields.Selection(
        [("free", "Free"), ("reserved", "Reserved"), ("charging", "Charging"), ("full", "Car full"), ("offline", "Offline")],
        default="free", required=True,
    )
    user_id = fields.Many2one("res.users", string="Used by")
    reserved_entry_id = fields.Many2one("ev.charge.queue", string="Reserved for")
    reserved_user_id = fields.Many2one(related="reserved_entry_id.user_id", string="Reserved user")
    reserved_until = fields.Datetime(related="reserved_entry_id.expire_at")
    vehicle_id = fields.Many2one("fleet.vehicle", groups="fleet.fleet_group_user")
    vehicle_name = fields.Char("Car")
    session_start = fields.Datetime()
    session_status = fields.Char("Smappee status")
    session_rfid = fields.Char("Session RFID")
    start_reading = fields.Float()
    current_reading = fields.Float()
    energy_kwh = fields.Float("Energy (kWh)", compute="_compute_energy", digits=(16, 2))
    duration_display = fields.Char("Duration", compute="_compute_duration")
    full_since = fields.Datetime()
    full_reminded = fields.Boolean()
    last_sync = fields.Datetime()
    is_mine = fields.Boolean(compute="_compute_is_mine")
    is_reserved_for_me = fields.Boolean(compute="_compute_is_mine")

    @api.depends("start_reading", "current_reading")
    def _compute_energy(self):
        for charger in self:
            charger.energy_kwh = max(charger.current_reading - charger.start_reading, 0.0) if charger.current_reading else 0.0

    @api.depends("session_start", "state")
    def _compute_duration(self):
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

    # ------------------------------------------------------------------ actions

    def action_start_charging(self):
        self.ensure_one()
        if self.state in ("charging", "full"):
            if self.user_id and not self.is_mine:
                raise UserError(self.env._("%s is already used by %s.", self.name, self.user_id.name))
            self.sudo()._claim(self.env.user)
            return
        if self.state == "reserved" and not self.is_reserved_for_me and not self.env.user.has_group("base.group_system"):
            raise UserError(self.env._("%s is reserved for %s.", self.name, self.reserved_user_id.name))
        user = self.reserved_user_id if self.state == "reserved" else self.env.user
        self.sudo()._start_session(user, fields.Datetime.now())

    def action_leaving_soon(self):
        self.ensure_one()
        self._check_mine()
        nxt = self.env["ev.charge.queue"].sudo()._next_waiting()
        if nxt:
            self._notify(
                self.env._("%(who)s is leaving %(charger)s in 2 min, get ready %(next)s!",
                           who=self.env.user.name, charger=self.name, next="{mention}"),
                nxt.user_id,
            )
        else:
            self._notify(self.env._("%(who)s is leaving %(charger)s in 2 min, nobody in the queue.",
                                    who=self.env.user.name, charger=self.name))

    def action_release(self):
        self.ensure_one()
        self._check_mine()
        self.sudo()._end_session()
        self.env["ev.charger"].sudo()._dispatch()

    def action_sync_now(self):
        self.env["ev.charger"].sudo()._cron_sync()

    def _check_mine(self):
        if not self.is_mine and not self.env.user.has_group("base.group_system"):
            raise UserError(self.env._("You are not the one using %s.", self.name))

    # --------------------------------------------------------------- internals

    def _start_session(self, user, start, session=None):
        self.ensure_one()
        queue = self.env["ev.charge.queue"]
        entry = self.reserved_entry_id
        if entry and user and entry.user_id != user:
            entry.write({"state": "waiting", "charger_id": False, "called_at": False, "expire_at": False})
            self._notify(self.env._("%(charger)s was taken by %(who)s, %(next)s you keep your place at the top.",
                                    charger=self.name, who=user.name, next="{mention}"), entry.user_id)
            entry = queue
        if not entry and user:
            entry = queue.search([("user_id", "=", user.id), ("state", "in", ("waiting", "called"))], limit=1)
        entry.write({"state": "charging", "charger_id": self.id})
        vals = {
            "state": "charging",
            "user_id": user.id if user else False,
            "reserved_entry_id": False,
            "session_start": start,
            "full_since": False,
            "full_reminded": False,
        }
        if session:
            vals.update(self._session_vals(session))
        self.write(vals)

    @api.model
    def _find_owner(self, rfid):
        if not rfid:
            return self.env["res.users"], self.env["fleet.vehicle"]
        vehicle = self.env["fleet.vehicle"].sudo().search([("ev_charge_card_rfid", "=", rfid)], limit=1)
        user = vehicle.driver_employee_id.user_id
        if not user:
            user = self.env["res.users"].sudo().search([("ev_rfid", "=", rfid)], limit=1)
        return user, vehicle

    def _claim(self, user):
        self.ensure_one()
        self.env["ev.charge.queue"].search(
            [("user_id", "=", user.id), ("state", "in", ("waiting", "called"))]
        ).write({"state": "charging", "charger_id": self.id})
        self.user_id = user
        self._learn_rfid(user)

    def _learn_rfid(self, user):
        self.ensure_one()
        rfid = self.session_rfid
        if not rfid or any(self._find_owner(rfid)):
            return
        vehicles = self.env["fleet.vehicle"].sudo().search(
            [("driver_employee_id.user_id", "=", user.id), ("ev_charge_card_rfid", "=", False)]
        )
        if len(vehicles) == 1:
            vehicles.ev_charge_card_rfid = rfid
            self.write({"vehicle_id": vehicles.id, "vehicle_name": vehicles.display_name})
        else:
            user.sudo().ev_rfid = rfid

    def _end_session(self):
        for charger in self:
            self.env["ev.charge.queue"].search(
                [("charger_id", "=", charger.id), ("state", "=", "charging")]
            ).write({"state": "done"})
            charger.write({
                "state": "free", "user_id": False, "reserved_entry_id": False, "session_start": False,
                "vehicle_id": False, "vehicle_name": False,
                "session_status": False, "session_rfid": False, "start_reading": 0.0, "current_reading": 0.0,
                "full_since": False, "full_reminded": False,
            })

    def _session_vals(self, session):
        return {
            "session_status": session.get("status"),
            "session_rfid": session.get("rfid") or False,
            "start_reading": session.get("startReading") or 0.0,
            "current_reading": session.get("stopReading") or session.get("currentReading") or 0.0,
        }

    @api.model
    def _dispatch(self):
        queue = self.env["ev.charge.queue"]
        timeout = int(self.env["ir.config_parameter"].sudo().get_param("ev_charging_queue.claim_timeout", 10))
        for charger in self.search([("state", "=", "free")]):
            entry = queue._next_waiting()
            if not entry:
                break
            now = fields.Datetime.now()
            entry.write({"state": "called", "charger_id": charger.id, "called_at": now,
                         "expire_at": now + timedelta(minutes=timeout)})
            charger.write({"state": "reserved", "reserved_entry_id": entry.id})
            charger._notify(
                self.env._("%(next)s you can go charge on %(charger)s! You have %(min)s min to plug in.",
                           next="{mention}", charger=charger.name, min=timeout),
                entry.user_id,
            )

    @api.model
    def _cron_sync(self):
        api_client = self.env["ev.smappee.api"]
        if api_client._is_configured():
            for charger in self.search([("serial_number", "!=", False)]):
                try:
                    session = api_client._get_active_session(charger.serial_number)
                except (requests.RequestException, UserError, ValueError) as e:
                    _logger.warning("Smappee sync failed for %s: %s", charger.name, e)
                    continue
                charger._apply_session(session)
        self._expire_reservations()
        self._remind_full()
        self._dispatch()

    def _apply_session(self, session):
        self.ensure_one()
        self.last_sync = fields.Datetime.now()
        if not session:
            if self.state in ("charging", "full", "offline"):
                self._end_session()
            return
        status = session.get("status")
        start = datetime.fromtimestamp(session["from"] / 1000, tz=timezone.utc).replace(tzinfo=None) if session.get("from") else fields.Datetime.now()
        if self.state in ("free", "reserved", "offline"):
            rfid_user, vehicle = self._find_owner(session.get("rfid"))
            user = rfid_user or self.reserved_entry_id.user_id
            self._start_session(user, start, session)
            if vehicle:
                self.write({"vehicle_id": vehicle.id, "vehicle_name": vehicle.display_name})
        else:
            self.write(self._session_vals(session))
        if status in CHARGING_STATUSES:
            if self.state == "full":
                self.write({"state": "charging", "full_since": False, "full_reminded": False})
        elif self.state == "charging":
            self.write({"state": "full", "full_since": fields.Datetime.now()})
            if self.user_id:
                self._notify(self.env._("%(who)s your car on %(charger)s looks full (%(kwh).1f kWh).",
                                        who="{mention}", charger=self.name, kwh=self.energy_kwh), self.user_id)

    @api.model
    def _expire_reservations(self):
        expired = self.env["ev.charge.queue"].search([("state", "=", "called"), ("expire_at", "<", fields.Datetime.now())])
        for entry in expired:
            charger = entry.charger_id
            entry.write({"state": "expired"})
            if charger.reserved_entry_id == entry:
                charger.write({"state": "free", "reserved_entry_id": False})
            charger._notify(self.env._("%(who)s didn't plug in on time, passing %(charger)s to the next one.",
                                       who=entry.user_id.name, charger=charger.name))

    @api.model
    def _remind_full(self):
        minutes = int(self.env["ir.config_parameter"].sudo().get_param("ev_charging_queue.full_reminder", 15))
        limit = fields.Datetime.now() - timedelta(minutes=minutes)
        waiting = self.env["ev.charge.queue"].search_count([("state", "=", "waiting")])
        for charger in self.search([("state", "=", "full"), ("full_reminded", "=", False), ("full_since", "<", limit)]):
            if waiting and charger.user_id:
                charger._notify(self.env._("%(who)s your car on %(charger)s has been full for %(min)s min, people are waiting, please move it.",
                                           who="{mention}", charger=charger.name, min=minutes), charger.user_id)
            charger.full_reminded = True

    def _notify(self, text, users=None):
        users = users or self.env["res.users"]
        channel = self.env.ref("ev_charging_queue.channel_ev_charging", raise_if_not_found=False)
        mentions = Markup(", ").join(
            Markup('<a href="#" data-oe-model="res.partner" data-oe-id="%s" class="o_mail_redirect">@%s</a>')
            % (u.partner_id.id, u.name) for u in users
        )
        if channel:
            channel.sudo().message_post(
                body=escape(text).replace("{mention}", mentions),
                partner_ids=users.partner_id.ids,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )
