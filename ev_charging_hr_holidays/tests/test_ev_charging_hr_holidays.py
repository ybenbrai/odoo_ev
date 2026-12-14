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
        leave_type = cls.env["hr.leave.type"].create({
            "name": "EV Test Time Off",
            "requires_allocation": False,
            "request_unit": "day",
            "leave_validation_type": "no_validation",
        })
        leave = cls.env["hr.leave"].with_context(tracking_disable=True).create({
            "name": "Day off",
            "employee_id": cls.user_2.employee_id.id,
            "holiday_status_id": leave_type.id,
            "request_date_from": date(2026, 12, 9),
            "request_date_to": date(2026, 12, 9),
        })
        if leave.state != "validate":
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
