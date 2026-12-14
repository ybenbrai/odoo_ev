from datetime import timedelta
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvCharging(EvChargingCommon):

    def test_join_free_charger_reserves_it(self):
        entry = self.join(self.user_1)
        self.assertEqual(entry.location_id, self.location_a, "Default location comes from the employee")
        self.assertEqual(entry.state, "called")
        self.assertEqual(self.charger_a.state, "reserved")
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1)
        self.assertIn("you can go charge", str(self.location_a.ev_channel_id.message_ids[0].body))
        self.assertNotified(self.user_1, "you can go charge")

    def test_queue_is_per_location(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry = self.join(self.user_2)
        self.assertEqual(entry.state, "waiting")
        self.assertEqual(self.charger_b.state, "free", "A free charger elsewhere must not take Office A's queue")
        self.assertEqual(entry.position, 1)

    def test_release_calls_next(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        entry_3 = self.join(self.user_3)
        self.assertEqual(entry_3.position, 2)
        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(entry_2.state, "called")
        self.assertEqual(entry_3.state, "waiting")
        self.assertEqual(self.charger_a.reserved_user_id, self.user_2)

    def test_reservation_expires(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        entry_3 = self.join(self.user_3)
        self.charger_a.with_user(self.user_1).action_release()
        entry_2.expire_at = fields.Datetime.now() - timedelta(minutes=1)
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(entry_2.state, "expired")
        self.assertEqual(entry_3.state, "called")

    def test_leave_frees_reservation(self):
        entry = self.join(self.user_1)
        entry.with_user(self.user_1).action_leave()
        self.assertEqual(entry.state, "cancelled")
        self.assertEqual(self.charger_a.state, "free")

    def test_cannot_join_twice(self):
        self.join(self.user_1)
        with self.assertRaises(UserError):
            self.join(self.user_1)

    def test_cannot_touch_others_entries(self):
        entry = self.join(self.user_1)
        with self.assertRaises(AccessError):
            entry.with_user(self.user_2).write({"state": "cancelled"})
        with self.assertRaises(UserError):
            self.charger_a.with_user(self.user_2).action_release()

    def test_sync_without_change_does_not_refresh_screens(self):
        session = {"status": "charging", "rfid": "CARD-1", "start_reading": 10.0, "current_reading": 12.5}
        self.charger_a._apply_session(session)
        with patch.object(type(self.charger_a), "_notify_refresh") as refresh:
            self.charger_a._apply_session(dict(session))
            self.charger_b._apply_session(None)
        refresh.assert_not_called()
        with patch.object(type(self.charger_a), "_notify_refresh") as refresh:
            self.charger_a._apply_session({**session, "current_reading": 14.0})
        refresh.assert_called()

    def test_session_flow_and_card_learning(self):
        self.join(self.user_1)
        self.charger_a._apply_session({"status": "charging", "rfid": "CARD-1", "start_reading": 10.0, "current_reading": 12.5})
        self.assertEqual(self.charger_a.state, "charging")
        self.assertEqual(self.charger_a.user_id, self.user_1, "No known card: the reserved user is assumed")
        self.assertAlmostEqual(self.charger_a.energy_kwh, 2.5)

        self.charger_a.with_user(self.user_1).action_start_charging()
        self.assertEqual(self.user_1.ev_card_rfid, "CARD-1", "Confirming the session learns the card")

        self.charger_a._apply_session({"status": "suspended", "rfid": "CARD-1"})
        self.assertEqual(self.charger_a.state, "full")
        self.charger_a._apply_session(None)
        self.assertEqual(self.charger_a.state, "free")

    def test_known_card_wins_over_reservation(self):
        self.user_2.ev_card_rfid = "CARD-2"
        entry_1 = self.join(self.user_1)
        self.charger_a._apply_session({"status": "charging", "rfid": "CARD-2"})
        self.assertEqual(self.charger_a.user_id, self.user_2)
        self.assertEqual(entry_1.state, "waiting", "The skipped user keeps their place")

    def test_employee_cannot_edit_queue_directly(self):
        entry = self.join(self.user_1)
        with self.assertRaises(AccessError):
            entry.with_user(self.user_1).write({"queued_at": "2000-01-01 00:00:00"})
        with self.assertRaises(AccessError):
            self.Queue.with_user(self.user_2).create({"location_id": self.location_a.id, "state": "called"})

    def test_join_menu_action_as_employee(self):
        action = self.env.ref("ev_charging.ev_charge_queue_action_join").with_user(self.user_1)
        self.assertEqual(action.run()["params"]["next"]["res_model"], "ev.charger")
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1)

    def test_cannot_join_while_charging(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        with self.assertRaises(UserError):
            self.join(self.user_1)
        with self.assertRaises(UserError):
            self.charger_b.with_user(self.user_1).action_start_charging()

    def test_join_without_known_location_asks_for_it(self):
        self.env["hr.employee"].search([("user_id", "=", self.user_1.id)]).work_location_id = False
        action = self.Queue.with_user(self.user_1).action_join()
        self.assertEqual(action["res_model"], "ev.charge.queue.join")
        wizard = self.env["ev.charge.queue.join"].with_user(self.user_1).create({"location_id": self.location_b.id})
        self.assertIn(self.location_a, wizard.available_location_ids)
        wizard.action_join()
        self.assertEqual(self.charger_b.reserved_user_id, self.user_1)

    def test_already_charging_message_comes_first(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.env["hr.employee"].search([("user_id", "=", self.user_1.id)]).work_location_id = False
        with self.assertRaisesRegex(UserError, "already charging"):
            self.Queue.with_user(self.user_1).action_join()

    def test_cannot_join_location_without_chargers(self):
        empty = self.env["hr.work.location"].create({"name": "Empty", "address_id": self.env.company.partner_id.id})
        with self.assertRaises(UserError):
            self.join(self.user_1, empty)
        with self.assertRaises(UserError):
            self.Queue.with_user(self.user_1).action_join(999999)

    def test_charging_elsewhere_frees_reservation(self):
        charger_a2 = self.env["ev.charger"].create({"name": "A2", "location_id": self.location_a.id})
        charger_a2.with_user(self.user_2).action_start_charging()
        entry = self.join(self.user_1)
        self.assertEqual(self.charger_a.reserved_user_id, self.user_1)
        charger_a2.with_user(self.user_2).action_release()
        self.assertEqual(charger_a2.state, "free")
        charger_a2._start_session(self.user_1, {})
        self.assertEqual(entry.state, "charging")
        self.assertEqual(entry.charger_id, charger_a2)
        self.assertEqual(self.charger_a.state, "free")

    def test_archive_or_delete_charger_releases_queue(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        self.charger_a.action_archive()
        self.assertEqual(self.charger_a.state, "free")
        self.assertEqual(entry_2.state, "waiting")
        charger_a2 = self.env["ev.charger"].create({"name": "A2", "location_id": self.location_a.id})
        self.env["ev.charger"]._dispatch()
        self.assertEqual(entry_2.state, "called")
        charger_a2.unlink()
        self.assertEqual(entry_2.state, "waiting", "Losing the charger must not cost the turn")

    def test_full_reminder_waits_for_someone_in_queue(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.charger_a.write({"state": "full", "full_since": fields.Datetime.now() - timedelta(hours=1)})
        self.env["ev.charger"]._remind_full()
        self.assertFalse(self.charger_a.full_reminded)
        self.join(self.user_2)
        self.env["ev.charger"]._remind_full()
        self.assertTrue(self.charger_a.full_reminded)

    def test_sync_now_is_for_managers(self):
        with self.assertRaises(AccessError):
            self.charger_a.with_user(self.user_1).action_sync_now()

    def test_qr_label_and_refresh(self):
        self.assertTrue(self.charger_a.qr_url.endswith(f"/web#model=ev.charger&id={self.charger_a.id}&view_type=form"))
        report = self.env.ref("ev_charging.ev_charger_report_qr_label")
        self.assertEqual(report.binding_model_id.model, "ev.charger")
        self.env["bus.bus"].sudo().search([]).unlink()
        self.join(self.user_1)
        self.env.cr.precommit.run()
        self.assertTrue(self.env["bus.bus"].sudo().search([("message", "ilike", "ev_charging/refresh")]))

    def test_session_history_and_status(self):
        Queue = self.Queue.with_user(self.user_1)
        self.assertEqual(Queue.get_my_status()["type"], "none")
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "charging")])
        self.assertTrue(entry.started_at, "Charging without queueing still records a session")
        self.assertEqual(Queue.get_my_status()["type"], "charging")

        self.join(self.user_2)
        self.join(self.user_3)
        status = self.Queue.with_user(self.user_3).get_my_status()
        self.assertEqual((status["type"], status["position"]), ("waiting", 2))
        self.assertGreater(status["wait_minutes"], self.Queue.with_user(self.user_2).get_my_status()["wait_minutes"])

        self.charger_a.write({"start_reading": 10.0, "current_reading": 17.5})
        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(entry.state, "done")
        self.assertAlmostEqual(entry.energy_kwh, 7.5)
        self.assertTrue(entry.ended_at)
        self.assertEqual(self.Queue.with_user(self.user_2).get_my_status()["type"], "called")

    def test_notify_when_free(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.charger_a.with_user(self.user_2).action_notify_when_free()
        self.assertEqual(self.Queue.with_user(self.user_2).get_my_status()["type"], "watching")
        self.charger_a.with_user(self.user_1).action_release()
        self.assertFalse(self.location_a.ev_watcher_ids)
        self.assertNotified(self.user_2, "a charger is free")
        with self.assertRaises(UserError):
            self.charger_b.with_user(self.user_2).action_notify_when_free()

    def test_leaving_soon_releases_manual_charger(self):
        self.env["ir.config_parameter"].set_param("ev_charging.leaving_delay", 5)
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        self.charger_a.with_user(self.user_1).action_leaving_soon()
        self.assertIn("in 5 min", str(self.location_a.ev_channel_id.message_ids[0].body))
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(self.charger_a.state, "charging", "Not released before the announced time")
        self.charger_a.leaving_at = fields.Datetime.now() - timedelta(seconds=1)
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(self.charger_a.state, "reserved")
        self.assertEqual(entry_2.state, "called")
        self.assertFalse(self.charger_a.leaving_at)

    def test_zone_in_pings(self):
        self.charger_a.zone = "P-2"
        self.assertEqual(self.charger_a.display_name, "P-2 - A1")
        self.join(self.user_1)
        self.assertIn("P-2 - A1", str(self.location_a.ev_channel_id.message_ids[0].body))
        self.assertEqual(self.Queue.with_user(self.user_1).get_my_status()["charger"], "P-2 - A1")

    def test_own_location_policy(self):
        self.env.company.ev_location_policy = "own"
        with self.assertRaises(UserError):
            self.join(self.user_1, self.location_b)
        with self.assertRaises(UserError):
            self.charger_b.with_user(self.user_1).action_start_charging()
        self.location_b.ev_open_to_all = True
        self.join(self.user_1, self.location_b)
        self.location_b.ev_open_to_all = False
        self.user_2.ev_allowed_location_ids = self.location_b
        self.assertTrue(self.user_2._ev_can_charge_at(self.location_b))
        self.assertFalse(self.user_3._ev_can_charge_at(self.location_b))

    def test_several_queues_released_at_plug_in(self):
        self.env.company.ev_max_queues = 2
        self.charger_a.with_user(self.user_3).action_start_charging()
        charger_b2 = self.env["ev.charger"].create({"name": "B2", "location_id": self.location_b.id})
        self.charger_b.with_user(self.user_2).action_start_charging()
        entry_a = self.join(self.user_1, self.location_a)
        entry_b = self.join(self.user_1, self.location_b)
        self.assertEqual(entry_b.state, "called", "B2 is free")
        with self.assertRaises(UserError):
            self.join(self.user_1, self.location_a)
        self.charger_a.with_user(self.user_3).action_release()
        self.assertEqual(entry_a.state, "called")
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.assertEqual(entry_a.state, "charging")
        self.assertEqual(entry_b.state, "cancelled")
        self.assertEqual(charger_b2.state, "free")

    def test_max_one_queue_by_default(self):
        self.charger_a.with_user(self.user_3).action_start_charging()
        self.charger_b.with_user(self.user_2).action_start_charging()
        self.join(self.user_1, self.location_a)
        with self.assertRaises(UserError):
            self.join(self.user_1, self.location_b)

    def test_cron_runs_only_with_chargers(self):
        cron = self.env.ref("ev_charging.ir_cron_ev_charging_sync")
        chargers = self.env["ev.charger"].search([])
        self.assertTrue(cron.active)
        chargers.action_archive()
        self.assertFalse(cron.active)
        chargers.action_unarchive()
        self.assertTrue(cron.active)

    def test_map_data(self):
        self.charger_a.write({"map_position_x": 25.0, "map_position_y": 60.0, "zone": "P-1"})
        self.charger_a.with_user(self.user_1).action_start_charging()
        locations = {location["id"]: location for location in self.env["ev.charger"].with_user(self.user_1).get_map_data()}
        charger = locations[self.location_a.id]["chargers"][0]
        self.assertEqual((charger["x"], charger["y"], charger["zone"]), (25.0, 60.0, "P-1"))
        self.assertEqual((charger["state"], charger["user"]), ("charging", self.user_1.name))
        self.assertTrue(charger["is_mine"])
        self.assertEqual(charger["session_start"], fields.Datetime.to_string(self.charger_a.session_start))
        status = self.Queue.with_user(self.user_1).get_my_status()
        self.assertEqual(status["session_start"], charger["session_start"])
        self.assertFalse(locations[self.location_a.id]["can_move"])
        self.assertFalse(locations[self.location_a.id]["image_unique"])
        self.assertEqual(locations[self.location_a.id]["counts"]["charging"], 1)
        self.assertFalse(locations[self.location_a.id]["can_edit_plan"])
        self.join(self.user_2, self.location_a)
        locations = {location["id"]: location for location in self.env["ev.charger"].with_user(self.user_3).get_map_data()}
        self.assertEqual([person["name"] for person in locations[self.location_a.id]["queue"]], [self.user_2.name])
        with self.assertRaises(AccessError):
            self.charger_a.with_user(self.user_2).write({"map_position_x": 10.0})

    def test_chatter_tracks_sessions(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.env.cr.precommit.run()
        history = self.charger_a.message_ids.filtered(lambda message: message.tracking_value_ids)
        self.assertTrue(history, "the session start is logged in the chatter")
        self.assertFalse(self.charger_a.message_ids.filtered(lambda message: message.message_type == "user_notification"))

    def test_join_confirms_with_a_notification(self):
        self.charger_a.with_user(self.user_3).action_start_charging()
        action = self.Queue.with_user(self.user_1).with_context(ev_open_chargers=True).action_join()
        self.assertEqual(action["tag"], "display_notification")
        self.assertIn("#1 at Office A", action["params"]["message"])
        self.assertEqual(action["params"]["next"]["res_model"], "ev.charger")
        action = self.charger_b.with_user(self.user_2).action_join_queue()
        self.assertEqual(action["params"]["title"], "It's your turn!")
        self.assertEqual(action["params"]["next"]["type"], "ir.actions.act_window_close")

    def test_called_person_can_use_any_free_charger(self):
        charger_a2 = self.env["ev.charger"].create({"name": "A2", "location_id": self.location_a.id, "zone": "P-2"})
        entry = self.join(self.user_1)
        reserved = entry.charger_id
        other = (self.charger_a | charger_a2) - reserved
        self.assertIn("or any other free charger", str(self.location_a.ev_channel_id.message_ids[0].body))
        self.assertTrue(self.Queue.with_user(self.user_1).get_my_status()["any_free"])
        other.with_user(self.user_1).action_start_charging()
        self.assertEqual((entry.state, entry.charger_id), ("charging", other))
        self.assertEqual(reserved.state, "free")

    def test_plugged_in_twice_keeps_one_session(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.charger_a.with_user(self.user_1).action_start_charging()
        sessions = self.Queue.search([("user_id", "=", self.user_1.id)])
        self.assertEqual(len(sessions), 1, "A second click (or a second tab) must not open a second session")

    def test_one_open_place_per_queue_in_database(self):
        self.join(self.user_1)
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.Queue.create({"user_id": self.user_1.id, "location_id": self.location_a.id})

    def test_employee_sets_own_charge_card(self):
        self.user_2.with_user(self.user_2).write({"ev_my_card_rfid": "OWN-CARD"})
        self.assertEqual(self.user_2.ev_card_rfid, "OWN-CARD")
        self.assertEqual(self.user_2.with_user(self.user_2).ev_my_card_rfid, "OWN-CARD")
        with self.assertRaises(AccessError):
            self.user_3.with_user(self.user_2).write({"ev_my_card_rfid": "NOT-MINE"})

    def test_charge_cards_and_history_are_private(self):
        self.user_1.ev_card_rfid = "CARD-1"
        self.assertFalse(self.user_1.with_user(self.user_2).ev_my_card_rfid, "Colleagues don't see the card")
        with self.assertRaises(AccessError):
            self.user_1.with_user(self.user_2).read(["ev_card_rfid"])
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.charger_a.with_user(self.user_1).action_release()
        self.join(self.user_3)
        visible = self.Queue.with_user(self.user_2).search([("user_id", "in", (self.user_1 | self.user_3).ids)])
        self.assertEqual(visible.user_id, self.user_3, "Others' finished sessions are hidden, the queue is not")
        self.assertEqual(len(self.Queue.with_user(self.user_1).search([("state", "=", "done")])), 1)

    def test_session_cost_measured_and_estimated(self):
        self.env.company.ev_price_per_kwh = 0.30
        self.location_a.ev_price_per_kwh = 0.25
        self.charger_a.write({"power_kw": 11.0})
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "charging")])
        entry.started_at = fields.Datetime.now() - timedelta(hours=2)
        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(entry.state, "done")
        self.assertTrue(entry.energy_estimated, "A charger without meter estimates the energy from its power")
        self.assertAlmostEqual(entry.energy_kwh, 22.0, delta=0.1)
        self.assertEqual(entry.price_per_kwh, 0.25, "The location price wins over the company price")
        self.assertAlmostEqual(entry.cost, 5.5, delta=0.05)

        self.charger_b.with_user(self.user_2).action_start_charging()
        self.charger_b.sudo().write({"start_reading": 100.0, "current_reading": 112.5})
        self.charger_b.with_user(self.user_2).action_release()
        entry_b = self.Queue.search([("user_id", "=", self.user_2.id), ("state", "=", "done")])
        self.assertFalse(entry_b.energy_estimated)
        self.assertEqual(entry_b.energy_kwh, 12.5, "Measured energy is kept as is")
        self.assertEqual(entry_b.price_per_kwh, 0.30, "Without a location price, the company price applies")
        self.assertAlmostEqual(entry_b.cost, 3.75, delta=0.01)

        self.location_a.ev_price_per_kwh = 0.50
        self.assertAlmostEqual(entry.cost, 5.5, delta=0.05, msg="A price change does not rewrite past sessions")

    def test_session_without_power_or_price_costs_nothing(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        self.charger_a.with_user(self.user_1).action_release()
        entry = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "done")])
        self.assertEqual((entry.energy_kwh, entry.cost, entry.energy_estimated), (0.0, 0.0, False))

    def test_co2_avoided(self):
        self.env.company.write({"ev_co2_fossil_g_km": 120.0, "ev_co2_grid_g_kwh": 150.0, "ev_consumption_kwh_100km": 18.0})
        self.charger_b.with_user(self.user_2).action_start_charging()
        self.charger_b.sudo().write({"start_reading": 0.0, "current_reading": 18.0})
        self.charger_b.with_user(self.user_2).action_release()
        entry = self.Queue.search([("user_id", "=", self.user_2.id), ("state", "=", "done")])
        self.assertAlmostEqual(entry.distance_km, 100.0)
        self.assertAlmostEqual(entry.co2_avoided_kg, 12.0 - 2.7, msg="Fuel car emissions minus the electricity's")

    def test_problem_report_takes_charger_out_of_the_queue(self):
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry = self.join(self.user_2)
        wizard = self.env["ev.charger.problem"].with_user(self.user_3).create({
            "charger_id": self.charger_a.id, "description": "The cable is damaged",
        })
        wizard.action_report()
        self.assertTrue(self.charger_a.out_of_order)
        self.assertIn("The cable is damaged", str(self.charger_a.message_ids[0].body))
        self.assertNotified(self.env.ref("base.user_admin"), "The cable is damaged")

        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(self.charger_a.state, "free")
        self.assertEqual(entry.state, "waiting", "Nobody is called to a charger that is out of order")
        with self.assertRaises(UserError):
            self.charger_a.with_user(self.user_3).action_start_charging()
        with self.assertRaises(AccessError):
            self.charger_a.with_user(self.user_1).action_back_in_service()

        self.charger_a.action_back_in_service()
        self.assertFalse(self.charger_a.out_of_order)
        self.assertEqual(entry.state, "called", "Back in service, the charger calls the next person")

    def test_problem_on_reserved_charger_gives_the_turn_back(self):
        entry = self.join(self.user_1)
        self.assertEqual(entry.state, "called")
        self.charger_a.with_user(self.user_1)._report_problem("Broken screen")
        self.assertEqual(entry.state, "waiting", "The called person keeps their place for the next charger")
        self.assertEqual(self.charger_a.state, "free")
