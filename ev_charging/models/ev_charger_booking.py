from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MANAGER_GROUP = "ev_charging.ev_charging_group_manager"
OPEN_STATES = ("booked", "started")


class EvChargerBooking(models.Model):
    """A charger reserved for one person on a time slot.

    When the slot starts, the charger is reserved for that person like a turn in the queue.
    Until then, the queue does not send anyone to a charger whose slot starts soon.
    """
    _name = "ev.charger.booking"
    _description = "Charger Booking"
    _order = "start_at, id"

    user_id = fields.Many2one(
        "res.users", string="Booked By", required=True, index=True, default=lambda self: self.env.user,
    )
    charger_id = fields.Many2one("ev.charger", string="Charger", required=True, index=True, ondelete="cascade")
    location_id = fields.Many2one(related="charger_id.location_id", store=True, index=True)
    company_id = fields.Many2one(related="charger_id.company_id", store=True, index=True)
    start_at = fields.Datetime("From", required=True, index=True)
    end_at = fields.Datetime("To", required=True)
    entry_id = fields.Many2one("ev.charge.queue", string="Queue Entry", readonly=True, copy=False)
    state = fields.Selection(
        [
            ("booked", "Booked"),
            ("started", "Started"),
            ("done", "Done"),
            ("missed", "Missed"),
            ("cancelled", "Cancelled"),
        ],
        default="booked", required=True, readonly=True, index=True, copy=False,
    )
    busy_reminded = fields.Boolean(copy=False)

    @api.depends("charger_id", "user_id")
    def _compute_display_name(self):
        for booking in self:
            booking.display_name = f"{booking.charger_id.display_name} - {booking.user_id.name}"

    @api.model
    def _get_max_hours(self):
        return max(int(self.env["ir.config_parameter"].sudo().get_param("ev_charging.booking_max_hours", 4) or 0), 0) or 4

    @api.model
    def _get_hold_minutes(self):
        return max(int(self.env["ir.config_parameter"].sudo().get_param("ev_charging.booking_hold", 30) or 0), 0)

    @api.constrains("start_at", "end_at", "charger_id", "user_id", "state")
    def _check_slot(self):
        max_hours = self._get_max_hours()
        for booking in self.filtered(lambda b: b.state in OPEN_STATES):
            if booking.end_at <= booking.start_at:
                raise ValidationError(self.env._("A booking must end after it starts."))
            if booking.end_at - booking.start_at > timedelta(hours=max_hours):
                raise ValidationError(self.env._("A booking cannot last more than %s hours.", max_hours))
            overlap = [
                ("id", "!=", booking.id),
                ("state", "in", OPEN_STATES),
                ("start_at", "<", booking.end_at),
                ("end_at", ">", booking.start_at),
            ]
            if self.sudo().search_count([*overlap, ("charger_id", "=", booking.charger_id.id)], limit=1):
                raise ValidationError(self.env._("%s is already booked at that time.", booking.charger_id.display_name))
            if self.sudo().search_count([*overlap, ("user_id", "=", booking.user_id.id)], limit=1):
                raise ValidationError(self.env._("%s already has a booking at that time.", booking.user_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        if not self.env.user.has_group(MANAGER_GROUP):
            soon = fields.Datetime.now() - timedelta(minutes=5)
            for booking in bookings:
                if booking.user_id != self.env.user:
                    raise AccessError(self.env._("You can only book for yourself."))
                if booking.start_at < soon:
                    raise UserError(self.env._("A booking cannot start in the past."))
                if not self.env.user._ev_can_charge_at(booking.location_id):
                    raise UserError(self.env._("You are not allowed to charge at %s.", booking.location_id.name))
        self.env["ev.charger"]._notify_refresh()
        return bookings

    def write(self, vals):
        if not self.env.su and not self.env.user.has_group(MANAGER_GROUP) and (
            {"user_id", "charger_id"} & set(vals) or any(b.state != "booked" for b in self)
        ):
            raise UserError(self.env._("Only upcoming bookings can be moved; cancel and book again to change it."))
        self.env["ev.charger"]._notify_refresh()
        return super().write(vals)

    def action_cancel(self):
        """Cancel the booking; a charger already reserved for it goes back to the queue."""
        if not self.env.user.has_group(MANAGER_GROUP) and any(b.user_id != self.env.user for b in self):
            raise AccessError(self.env._("You can only cancel your own bookings."))
        for booking in self.sudo():
            if booking.state not in OPEN_STATES:
                raise UserError(self.env._("Only upcoming or started bookings can be cancelled."))
            entry = booking.entry_id
            if entry.state == "called":
                entry.state = "cancelled"
                entry.charger_id.filtered(lambda c: c.reserved_entry_id == entry).write(
                    {"state": "free", "reserved_entry_id": False},
                )
            booking.state = "cancelled"
        self.env["ev.charger"].sudo()._dispatch()

    @api.model
    def _get_held_chargers(self):
        """Return the chargers the queue must keep free for a booking starting soon."""
        limit = fields.Datetime.now() + timedelta(minutes=self._get_hold_minutes())
        return self.sudo().search([("state", "=", "booked"), ("start_at", "<=", limit)]).charger_id

    @api.model
    def _process(self):
        """Start the bookings whose slot began, and follow the ones already started."""
        now = fields.Datetime.now()
        for booking in self.sudo().search([("state", "=", "booked"), ("start_at", "<=", now)]):
            if booking.end_at <= now:
                booking.state = "missed"
            else:
                booking._start()
        for booking in self.sudo().search([("state", "=", "started")]):
            entry_state = booking.entry_id.state
            if entry_state == "done":
                booking.state = "done"
            elif entry_state in ("expired", "cancelled") or not booking.entry_id:
                booking.state = "missed"

    def _start(self):
        """Reserve the charger for the person who booked it, or ask the current driver to make room."""
        self.ensure_one()
        charger = self.charger_id
        Queue = self.env["ev.charge.queue"]
        if charger.state in ("charging", "full"):
            if charger.user_id == self.user_id:
                entry = Queue.search([("charger_id", "=", charger.id), ("state", "=", "charging")], limit=1)
                self.write({"state": "started", "entry_id": entry.id})
            elif not self.busy_reminded:
                self.busy_reminded = True
                charger._notify_location(
                    charger.location_id,
                    self.env._(
                        "%(mention)s %(user)s booked %(charger)s from now, please free it as soon as you can.",
                        mention=charger._get_mention(charger.user_id) if charger.user_id else "",
                        user=self.user_id.name,
                        charger=charger.display_name,
                    ),
                    charger.user_id | self.user_id,
                )
            return
        if charger.out_of_order and charger.state == "free":
            return
        reserved = charger.reserved_entry_id
        if charger.state == "reserved" and reserved.user_id == self.user_id:
            self.write({"state": "started", "entry_id": reserved.id})
            return
        if charger.state == "reserved" and reserved:
            reserved.write({"state": "waiting", "charger_id": False, "called_at": False, "expire_at": False})
            charger._notify_location(
                charger.location_id,
                self.env._(
                    "%(mention)s %(charger)s is booked by %(user)s now, you keep your place at the top.",
                    mention=charger._get_mention(reserved.user_id),
                    charger=charger.display_name,
                    user=self.user_id.name,
                ),
                reserved.user_id,
            )
        timeout = charger._get_claim_timeout()
        now = fields.Datetime.now()
        entry = Queue.search([
            ("user_id", "=", self.user_id.id),
            ("location_id", "=", charger.location_id.id),
            ("state", "in", ("waiting", "called")),
        ], limit=1)
        called = {"state": "called", "charger_id": charger.id, "called_at": now, "expire_at": now + timedelta(minutes=timeout)}
        if entry:
            entry.write(called)
        else:
            entry = Queue.create({"user_id": self.user_id.id, "location_id": charger.location_id.id, **called})
        charger.write({"state": "reserved", "reserved_entry_id": entry.id})
        self.write({"state": "started", "entry_id": entry.id})
        charger._notify_location(
            charger.location_id,
            self.env._(
                "%(mention)s your booking starts: go charge on %(charger)s! You have %(minutes)s min to plug in.",
                mention=charger._get_mention(self.user_id),
                charger=charger.display_name,
                minutes=timeout,
            ),
            self.user_id,
        )
