from datetime import timedelta
from unittest.mock import Mock, patch

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingSmappee(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.charger_a.write({"provider": "smappee", "smappee_serial_number": "6000000001"})

    def sync(self, raw_session):
        def fake_session(serial_number):
            return raw_session if serial_number == "6000000001" else None

        with patch.object(type(self.env["ev.smappee.api"]), "_get_active_session", side_effect=fake_session):
            self.env["ev.charger"]._cron_sync()

    def test_smappee_session_lifecycle(self):
        self.user_1.ev_card_rfid = "CARD-1"
        self.sync({"status": "CHARGING", "rfid": "CARD-1", "from": 1765370000000, "startReading": 100.0, "stopReading": 104.0})
        self.assertEqual(self.charger_a.state, "charging")
        self.assertEqual(self.charger_a.user_id, self.user_1)
        self.assertAlmostEqual(self.charger_a.energy_kwh, 4.0)

        self.sync({"status": "SUSPENDED", "rfid": "CARD-1", "from": 1765370000000, "startReading": 100.0, "stopReading": 110.0})
        self.assertEqual(self.charger_a.state, "full")

        entry = self.join(self.user_2)
        self.assertEqual(entry.state, "waiting")
        self.sync(None)
        self.assertEqual(self.charger_a.state, "reserved")
        self.assertEqual(entry.state, "called")

    def test_stopping_keeps_state(self):
        self.sync({"status": "CHARGING", "rfid": "X", "from": 1765370000000})
        self.sync({"status": "STOPPING", "rfid": "X", "from": 1765370000000})
        self.assertEqual(self.charger_a.state, "charging")

    def test_bad_payloads_do_not_block_cron(self):
        entry = self.join(self.user_3, self.location_b)
        api = type(self.env["ev.smappee.api"])
        with (
            patch.object(api, "_get_active_session", side_effect=TypeError("boom")),
            mute_logger("odoo.addons.ev_charging.models.ev_charger"),
        ):
            self.env["ev.charger"]._cron_sync()
        self.assertEqual(entry.state, "called", "Other locations are still dispatched")
        self.assertEqual(self.charger_a.state, "free")

    def test_401_logs_in_again(self):
        icp = self.env["ir.config_parameter"].sudo()
        for key, value in (("client_id", "a"), ("client_secret", "b"), ("username", "c"), ("password", "d"),
                           ("token", "OLD"), ("token_expiry", "9999999999")):
            icp.set_param(f"ev_charging_smappee.{key}", value)
        unauthorized = Mock(status_code=401)
        ok = Mock(status_code=200, json=Mock(return_value=[]))
        token = Mock(status_code=200, json=Mock(return_value={"access_token": "NEW", "expires_in": 3600}))
        module = "odoo.addons.ev_charging_smappee.models.ev_smappee_api.requests"
        with patch(f"{module}.get", side_effect=[unauthorized, ok]) as get, patch(f"{module}.post", return_value=token):
            self.assertIsNone(self.env["ev.smappee.api"]._get_active_session("6000000001"))
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer NEW")

    def test_error_body_is_not_a_session(self):
        self.sync(None)
        with patch("odoo.addons.ev_charging_smappee.models.ev_smappee_api.requests.get") as get:
            get.return_value = Mock(status_code=200, json=Mock(return_value={"error": "x"}))
            api = self.env["ev.smappee.api"]
            with patch.object(type(api), "_get_token", return_value="T"):
                self.assertIsNone(api._get_active_session("6000000001"))

    def test_leaving_soon_waits_for_unplug(self):
        self.user_1.ev_card_rfid = "CARD-1"
        session = {"status": "CHARGING", "rfid": "CARD-1", "from": 1765370000000}
        self.sync(session)
        self.charger_a.with_user(self.user_1).action_leaving_soon()
        self.charger_a.leaving_at = fields.Datetime.now() - timedelta(seconds=1)
        self.sync(session)
        self.assertEqual(self.charger_a.state, "charging", "Still plugged in: not released")
        self.assertTrue(self.charger_a.leaving_reminded)
        self.assertIn("still plugged in", str(self.location_a.ev_channel_id.message_ids[0].body))
        self.sync(None)
        self.assertEqual(self.charger_a.state, "free")
