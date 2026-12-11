from odoo.tests import tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingMaintenance(EvChargingCommon):

    def test_problem_creates_request_and_fix_brings_charger_back(self):
        entry = self.join(self.user_1)
        self.charger_a.with_user(self.user_2)._report_problem("Cable damaged")
        request = self.charger_a.maintenance_request_ids
        self.assertEqual(len(request), 1)
        self.assertEqual(request.maintenance_type, "corrective")
        self.assertEqual(request.owner_user_id, self.user_2)
        self.assertIn("Cable damaged", str(request.description))
        self.assertTrue(self.charger_a.equipment_id, "An equipment is created for the charger on its first problem")
        self.assertEqual(request.equipment_id, self.charger_a.equipment_id)
        self.assertEqual(self.charger_a.maintenance_open_count, 1)
        self.assertTrue(self.charger_a.out_of_order)
        self.assertEqual(entry.state, "waiting")

        request.stage_id = self.env.ref("maintenance.stage_3")
        self.assertFalse(self.charger_a.out_of_order, "A done request puts the charger back in service")
        self.assertEqual(entry.state, "called")

    def test_charger_stays_out_while_a_request_is_open(self):
        self.charger_a._report_problem("Screen broken")
        self.charger_a._report_problem("Cable damaged too")
        first, second = self.charger_a.maintenance_request_ids.sorted("id")
        self.assertEqual(first.equipment_id, second.equipment_id, "Both requests share the charger's equipment")
        first.stage_id = self.env.ref("maintenance.stage_3")
        self.assertTrue(self.charger_a.out_of_order)
        second.archive_equipment_request()
        self.assertFalse(self.charger_a.out_of_order)
