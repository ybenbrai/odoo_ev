from odoo.tests import new_test_user, tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingFleet(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Brand"})
        model = cls.env["fleet.vehicle.model"].create({"name": "EV", "brand_id": brand.id})
        cls.vehicle = cls.env["fleet.vehicle"].create({
            "model_id": model.id,
            "license_plate": "1-EVC-001",
            "driver_employee_id": cls.user_2.employee_id.id,
        })

    def test_card_on_vehicle_identifies_driver(self):
        self.vehicle.ev_card_rfid = "FLEET-1"
        self.charger_a._apply_session({"status": "charging", "rfid": "FLEET-1"})
        self.assertEqual(self.charger_a.user_id, self.user_2)
        self.assertIn("1-EVC-001", self.charger_a.vehicle_name)
        self.charger_a._apply_session(None)
        self.assertFalse(self.charger_a.vehicle_name)

    def test_card_learned_on_vehicle(self):
        self.charger_a._apply_session({"status": "charging", "rfid": "FLEET-2"})
        self.assertFalse(self.charger_a.user_id)
        self.charger_a.with_user(self.user_2).action_start_charging()
        self.assertEqual(self.vehicle.ev_card_rfid, "FLEET-2")
        self.assertFalse(self.user_2.ev_card_rfid)

    def test_pool_car_card_is_not_learned(self):
        pool = self.vehicle.copy({"license_plate": "1-POOL-01", "driver_employee_id": False, "driver_id": False})
        pool.ev_card_rfid = "POOL-1"
        self.charger_a._apply_session({"status": "charging", "rfid": "POOL-1"})
        self.charger_a.with_user(self.user_2).action_start_charging()
        self.assertFalse(self.vehicle.ev_card_rfid)
        self.assertFalse(self.user_2.ev_card_rfid)
        self.assertIn("1-POOL-01", self.charger_a.vehicle_name)

    def test_partner_only_driver_is_identified(self):
        no_employee_user = new_test_user(self.env, login="ev_no_employee", groups="base.group_user")
        self.vehicle.write({"driver_employee_id": False})
        self.vehicle.write({"driver_id": no_employee_user.partner_id.id, "ev_card_rfid": "P-1"})
        self.assertFalse(self.vehicle.driver_employee_id)
        self.charger_a._apply_session({"status": "charging", "rfid": "P-1"})
        self.assertEqual(self.charger_a.user_id, no_employee_user)

    def test_fleet_managers_are_charging_admins(self):
        fleet_manager = new_test_user(self.env, login="ev_fleet_manager", groups="fleet.fleet_group_manager")
        self.assertTrue(fleet_manager.has_group("ev_charging.ev_charging_group_manager"))
