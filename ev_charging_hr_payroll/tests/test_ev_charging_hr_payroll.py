from datetime import date, datetime

from odoo.tests import tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingHrPayroll(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.groups_id |= cls.env.ref("hr_payroll.group_hr_payroll_manager")
        structure_type = cls.env["hr.payroll.structure.type"].create({"name": "EV Test Employee"})
        cls.structure = cls.env["hr.payroll.structure"].create({"name": "EV Test Structure", "type_id": structure_type.id})
        structure_type.default_struct_id = cls.structure
        cls.input_type = cls.env["hr.payslip.input.type"].create({
            "name": "EV Charging",
            "code": "EVCHARGE",
            "struct_ids": [(4, cls.structure.id)],
        })
        cls.rule = cls.env["hr.salary.rule"].create({
            "name": "EV Charging Deduction",
            "code": "EVCHARGE",
            "sequence": 199,
            "category_id": cls.env.ref("hr_payroll.DED").id,
            "condition_select": "python",
            "condition_python": "result = 'EVCHARGE' in inputs",
            "amount_select": "code",
            "amount_python_compute": "result = -inputs['EVCHARGE'].amount",
            "struct_id": cls.structure.id,
        })
        cls.employee = cls.user_1.employee_id
        cls.env["hr.contract"].create({
            "name": "EV Test Contract",
            "employee_id": cls.employee.id,
            "date_start": date(2026, 1, 1),
            "wage": 3000.0,
            "structure_type_id": structure_type.id,
            "state": "open",
        })
        cls.env.company.write({"ev_billing_policy": "payslip", "ev_payroll_input_type_id": cls.input_type.id, "ev_price_per_kwh": 0.5})

    def _session(self, kwh, ended_at):
        self.charger_b.with_user(self.user_1).action_start_charging()
        self.charger_b.sudo().write({"start_reading": 0.0, "current_reading": kwh})
        self.charger_b.with_user(self.user_1).action_release()
        entry = self.Queue.search([("user_id", "=", self.user_1.id), ("state", "=", "done")], order="id desc", limit=1)
        entry.ended_at = ended_at
        return entry

    def _payslip(self):
        return self.env["hr.payslip"].create({
            "name": "November 2026",
            "employee_id": self.employee.id,
            "date_from": date(2026, 11, 1),
            "date_to": date(2026, 11, 30),
        })

    def test_cost_is_deducted_once(self):
        november = self._session(20.0, datetime(2026, 11, 10, 9))
        december = self._session(8.0, datetime(2026, 12, 3, 9))
        payslip = self._payslip()
        self.assertEqual(payslip.struct_id, self.structure)
        line = payslip.input_line_ids.filtered("ev_charging")
        self.assertEqual(line.input_type_id, self.input_type)
        self.assertAlmostEqual(line.amount, 10.0, msg="Only the sessions up to the end of the period")
        payslip.compute_sheet()
        self.assertAlmostEqual(payslip.line_ids.filtered(lambda line: line.code == "EVCHARGE").total, -10.0)
        payslip.action_payslip_done()
        self.assertEqual(november.payslip_id, payslip)
        self.assertFalse(december.payslip_id)
        self.assertFalse(self._payslip().input_line_ids.filtered("ev_charging"), "Paid sessions are not deducted again")

    def test_no_deduction_when_the_company_pays(self):
        self.env.company.ev_billing_policy = "company"
        self._session(20.0, datetime(2026, 11, 10, 9))
        self.assertFalse(self._payslip().input_line_ids.filtered("ev_charging"))

    def test_input_outside_the_structure_is_ignored(self):
        other_type = self.env["hr.payroll.structure.type"].create({"name": "Other"})
        self.input_type.struct_ids = self.env["hr.payroll.structure"].create({"name": "Other", "type_id": other_type.id})
        self._session(20.0, datetime(2026, 11, 10, 9))
        self.assertFalse(self._payslip().input_line_ids.filtered("ev_charging"))

    def test_changing_who_pays_does_not_deduct_the_past(self):
        self.env.company.ev_billing_policy = "company"
        self._session(20.0, datetime(2026, 11, 10, 9))
        self.env.company.ev_billing_policy = "payslip"
        self.assertFalse(self._payslip().input_line_ids.filtered("ev_charging"))

    def test_overlapping_payslips_deduct_a_session_once(self):
        session = self._session(20.0, datetime(2026, 11, 10, 9))
        first, second = self._payslip(), self._payslip()
        (first | second).compute_sheet()
        self.assertEqual(session.payslip_id, first)
        self.assertAlmostEqual(first.input_line_ids.filtered("ev_charging").amount, 10.0)
        self.assertFalse(second.input_line_ids.filtered("ev_charging"), "The session is already held by the first payslip")
        first.action_payslip_cancel()
        self.assertFalse(session.payslip_id, "Cancelling gives the session back")

    def test_refund_gives_the_sessions_back(self):
        deducted = self._session(20.0, datetime(2026, 11, 10, 9))
        payslip = self._payslip()
        payslip.compute_sheet()
        payslip.action_payslip_done()
        later = self._session(4.0, datetime(2026, 11, 26, 9))
        refund = self.env["hr.payslip"].browse(payslip.refund_sheet()["domain"][0][2])
        self.assertTrue(refund.credit_note)
        self.assertEqual(refund.ev_refunded_payslip_id, payslip)
        refund.action_payslip_done()
        self.assertFalse(later.payslip_id, "A refund never takes sessions")
        self.assertFalse(deducted.payslip_id, "Refunding the payslip cancels its deduction")
        correction = self._payslip()
        correction.compute_sheet()
        self.assertAlmostEqual(correction.input_line_ids.filtered("ev_charging").amount, 12.0)
