from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingBooking(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Booking = cls.env["ev.charger.booking"]

    def book(self, user, start_in=60, hours=2, charger=None):
        start = fields.Datetime.now() + timedelta(minutes=start_in)
        return self.Booking.with_user(user).create({
            "charger_id": (charger or self.charger_a).id,
            "start_at": start,
            "end_at": start + timedelta(hours=hours),
        })

    def start_now(self, booking):
        start = fields.Datetime.now() - timedelta(minutes=1)
        booking.sudo().write({"start_at": start, "end_at": start + timedelta(hours=2)})
        self.env["ev.charger"]._cron_sync()

    def test_booking_reserves_the_charger_when_it_starts(self):
        booking = self.book(self.user_1)
        self.assertEqual(booking.state, "booked")
        self.assertEqual(self.charger_a.booking_count, 1)
        self.start_now(booking)
        self.assertEqual(booking.state, "started")
        self.assertEqual(self.charger_a.state, "reserved")
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1)
        self.assertNotified(self.user_1, "your booking starts")

        self.charger_a.with_user(self.user_1).action_start_charging()
        self.assertEqual(self.charger_a.user_id, self.user_1)
        self.charger_a.with_user(self.user_1).action_release()
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(booking.state, "done")

    def test_booking_rules(self):
        self.book(self.user_1)
        with self.assertRaises(ValidationError, msg="Two bookings of one charger cannot overlap"):
            self.book(self.user_2, start_in=90)
        with self.assertRaises(ValidationError, msg="One person cannot book two chargers at once"):
            self.book(self.user_1, start_in=90, charger=self.charger_b)
        with self.assertRaises(ValidationError):
            self.book(self.user_2, start_in=300, hours=5)
        with self.assertRaises(UserError):
            self.book(self.user_2, start_in=-60)
        with self.assertRaises(AccessError):
            self.Booking.with_user(self.user_2).create({
                "charger_id": self.charger_b.id,
                "user_id": self.user_3.id,
                "start_at": fields.Datetime.now() + timedelta(hours=1),
                "end_at": fields.Datetime.now() + timedelta(hours=2),
            })
        self.assertTrue(self.book(self.user_2, start_in=180), "Right after another booking is fine")

    def test_queue_keeps_a_booked_charger_free(self):
        self.book(self.user_1, start_in=20)
        entry = self.join(self.user_2)
        self.assertEqual(entry.state, "waiting", "The charger is kept for the booking starting soon")
        self.assertEqual(self.charger_a.state, "free")

    def test_busy_charger_at_the_start_of_a_booking(self):
        self.charger_a.with_user(self.user_2).action_start_charging()
        booking = self.book(self.user_1)
        self.join(self.user_3)
        self.start_now(booking)
        self.assertEqual(booking.state, "booked")
        self.assertNotified(self.user_2, "please free it")
        self.charger_a.with_user(self.user_2).action_release()
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1, "The booking goes before the queue")
        self.assertEqual(booking.state, "started")

    def test_booking_takes_over_a_reservation_from_the_queue(self):
        entry = self.join(self.user_2)
        self.assertEqual(entry.state, "called")
        booking = self.book(self.user_1, start_in=120)
        self.start_now(booking)
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1)
        self.assertEqual(entry.state, "waiting", "The called person keeps the first place")
        self.assertNotified(self.user_2, "you keep your place at the top")

    def test_missed_booking_frees_the_charger_for_the_queue(self):
        booking = self.book(self.user_1)
        self.start_now(booking)
        waiting = self.join(self.user_2)
        booking.sudo().entry_id.expire_at = fields.Datetime.now() - timedelta(minutes=1)
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(booking.state, "missed")
        self.assertEqual(waiting.state, "called")

    def test_cancel(self):
        booking = self.book(self.user_1)
        with self.assertRaises(AccessError):
            booking.with_user(self.user_2).action_cancel()
        self.start_now(booking)
        waiting = self.join(self.user_2)
        booking.with_user(self.user_1).action_cancel()
        self.assertEqual(booking.state, "cancelled")
        self.assertEqual(waiting.state, "called", "A cancelled booking gives the charger back to the queue")

    def test_usage_report(self):
        Report = self.env["ev.charging.usage.report"]
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "charging")])
        hour = fields.Datetime.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
        entry.started_at = hour + timedelta(minutes=30)
        self.charger_a.with_user(self.user_1).action_release()
        entry.ended_at = hour + timedelta(minutes=90)
        self.env.flush_all()
        rows = Report.search([("charger_id", "=", self.charger_a.id), ("hour_start", "in", [hour, hour + timedelta(hours=1)])])
        self.assertEqual(sorted(rows.mapped("occupancy")), [50.0, 50.0], "30 minutes in each of the two hours")
        self.assertEqual(sum(rows.mapped("sessions")), 1)
        self.assertEqual(len(Report.search([("charger_id", "=", self.charger_a.id)])), 90 * 24 + 1,
                         "Idle hours are rows too, so averages are true occupancy")
        with self.assertRaises(AccessError):
            Report.with_user(self.user_1).search([])
