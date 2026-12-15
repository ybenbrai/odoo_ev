import importlib.util
import json
from pathlib import Path

from odoo.tests import HttpCase, tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


def load_bridge():
    path = Path(__file__).parent.parent / "bridge" / "ocpp_bridge.py"
    spec = importlib.util.spec_from_file_location("ocpp_bridge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def meter(value, unit="Wh"):
    return {"meterValue": [{"timestamp": "2026-12-15T09:00:00Z", "sampledValue": [
        {"value": "230", "measurand": "Voltage", "unit": "V"},
        {"value": str(value), "unit": unit},
    ]}]}


@tagged("post_install", "-at_install")
class TestEvChargingOcpp(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.charger_a.write({"provider": "ocpp", "ocpp_charge_point_id": "CP-A"})

    def send(self, action, payload):
        return self.charger_a._ocpp_handle(action, payload)

    def test_boot_and_heartbeat(self):
        boot = self.send("BootNotification", {"chargePointVendor": "Alfen", "chargePointModel": "Eve"})
        self.assertEqual(boot["status"], "Accepted")
        self.assertIn("currentTime", self.send("Heartbeat", {}))
        self.assertTrue(self.charger_a.ocpp_last_seen)
        self.assertEqual(self.send("Authorize", {"idTag": "CARD-1"}), {"idTagInfo": {"status": "Accepted"}})

    def test_ocpp_session_lifecycle(self):
        self.user_1.ev_card_rfid = "CARD-1"
        self.send("StatusNotification", {"connectorId": 1, "status": "Preparing", "errorCode": "NoError"})
        self.assertEqual(self.charger_a.state, "free")

        started = self.send("StartTransaction", {
            "connectorId": 1, "idTag": "CARD-1", "meterStart": 100000, "timestamp": "2026-12-15T08:00:00Z",
        })
        self.assertTrue(started["transactionId"])
        self.assertEqual(self.charger_a.state, "charging")
        self.assertEqual(self.charger_a.user_id, self.user_1, "The charge card tells who plugged in")
        self.assertEqual(str(self.charger_a.session_start), "2026-12-15 08:00:00")

        self.send("MeterValues", {"connectorId": 1, "transactionId": started["transactionId"], **meter(104500)})
        self.assertAlmostEqual(self.charger_a.energy_kwh, 4.5)
        self.send("MeterValues", {"connectorId": 1, "transactionId": started["transactionId"], **meter(105, "kWh")})
        self.assertAlmostEqual(self.charger_a.energy_kwh, 5.0)

        self.send("StatusNotification", {"connectorId": 1, "status": "SuspendedEV", "errorCode": "NoError"})
        self.assertEqual(self.charger_a.state, "full", "The car stopped drawing power")

        entry = self.join(self.user_2)
        self.assertEqual(entry.state, "waiting")
        self.send("StopTransaction", {"transactionId": started["transactionId"], "meterStop": 106000})
        self.assertEqual(self.charger_a.state, "reserved")
        self.assertEqual(entry.state, "called", "The next person is called as soon as the car leaves")
        session = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "done")])
        self.assertAlmostEqual(session.energy_kwh, 6.0, msg="The final meter reading is kept")
        self.assertFalse(self.charger_a.ocpp_transaction_id)

    def test_status_of_the_whole_station_is_ignored(self):
        self.send("StatusNotification", {"connectorId": 0, "status": "Unavailable", "errorCode": "NoError"})
        self.assertFalse(self.charger_a.ocpp_status)

    def test_unknown_card_then_claimed(self):
        self.send("StartTransaction", {"connectorId": 1, "idTag": "NEW-CARD", "meterStart": 0})
        self.assertEqual(self.charger_a.state, "charging")
        self.assertFalse(self.charger_a.user_id)
        self.charger_a.with_user(self.user_3).action_start_charging()
        self.assertEqual(self.charger_a.user_id, self.user_3)
        self.assertEqual(self.user_3.ev_card_rfid, "NEW-CARD", "The card is learned on the first session")

    def test_cron_keeps_the_pushed_state(self):
        self.send("StartTransaction", {"connectorId": 1, "idTag": "X", "meterStart": 0})
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(self.charger_a.state, "charging")

    def test_bridge_frames(self):
        bridge = load_bridge()
        calls = []

        def forward(action, payload):
            calls.append((action, payload))
            return {"currentTime": "now"}

        reply = bridge.handle_frame(json.dumps([2, "42", "Heartbeat", {}]), forward)
        self.assertEqual(json.loads(reply), [3, "42", {"currentTime": "now"}])
        self.assertEqual(calls, [("Heartbeat", {})])
        self.assertIsNone(bridge.handle_frame(json.dumps([3, "1", {}]), forward), "Answers need no answer")
        self.assertIsNone(bridge.handle_frame("not json", forward))

        def broken(action, payload):
            raise OSError("Odoo is down")

        error = json.loads(bridge.handle_frame(json.dumps([2, "7", "Heartbeat", {}]), broken))
        self.assertEqual(error[:3], [4, "7", "InternalError"])
        self.assertEqual(bridge.charge_point_id_from_path("/ocpp/CP%2D1/"), "CP-1")


@tagged("post_install", "-at_install")
class TestEvChargingOcppEndpoint(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].set_param("ev_charging_ocpp.bridge_token", "s3cret")
        location = cls.env["hr.work.location"].create({
            "name": "OCPP Office", "address_id": cls.env.company.partner_id.id,
        })
        cls.charger = cls.env["ev.charger"].create({
            "name": "OCPP 1", "location_id": location.id, "provider": "ocpp", "ocpp_charge_point_id": "CP-HTTP",
        })

    def post(self, charge_point_id, body, token="s3cret"):
        return self.url_open(
            f"/ev_charging/ocpp/{charge_point_id}",
            data=json.dumps(body),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )

    def test_endpoint(self):
        response = self.post("CP-HTTP", {"action": "BootNotification", "payload": {}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "Accepted")
        self.assertEqual(self.post("CP-HTTP", {"action": "Heartbeat", "payload": {}}, token="wrong").status_code, 401)
        self.assertEqual(self.post("CP-NONE", {"action": "Heartbeat", "payload": {}}).status_code, 404)
        self.assertEqual(self.post("CP-HTTP", {"action": "Heartbeat", "payload": []}).status_code, 400)
