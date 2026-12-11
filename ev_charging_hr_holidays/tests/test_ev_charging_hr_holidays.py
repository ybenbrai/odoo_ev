from datetime import date

from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
@freeze_time("2026-12-09 12:00:00")
class TestEvChargingHrHolidays(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        work_entry_type = cls.env["hr.work.entry.type"].create({
            "name": "EV Test Time Off",
            "code": "EVTESTLEAVE",
            "count_as": "absence",
            "requires_allocation": False,
            "request_unit": "day",
            "unit_of_measure": "day",
        })
        leave = cls.env["hr.leave"].with_context(tracking_disable=True).create({
            "name": "Day off",
            "employee_id": cls.user_2.employee_id.id,
            "work_entry_type_id": work_entry_type.id,
            "request_date_from": date(2026, 12, 9),
            "request_date_to": date(2026, 12, 9),
        })
        leave.action_approve()

    def test_people_on_time_off_are_skipped(self):
        self.assertTrue(self.user_2.employee_id.is_absent)
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        entry_3 = self.join(self.user_3)
        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(entry_2.state, "cancelled", "The place of someone on time off is released")
        self.assertEqual(entry_3.state, "called", "The next person at the office is called instead")
        self.assertNotified(self.user_2, "time off")

    def test_skipping_can_be_disabled(self):
        self.env.company.ev_skip_absent = False
        self.charger_a.with_user(self.user_1).action_start_charging()
        entry_2 = self.join(self.user_2)
        self.charger_a.with_user(self.user_1).action_release()
        self.assertEqual(entry_2.state, "called")
