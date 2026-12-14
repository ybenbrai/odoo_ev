from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingHrExpense(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        settings = cls.env["res.config.settings"].create({"ev_home_rate": 0.25})
        settings.execute()

    def _declare(self, user, kwh, month=date(2026, 11, 1)):
        wizard = self.env["ev.home.charge.declare"].with_user(user).create({"month": month, "energy_kwh": kwh})
        return wizard, wizard.action_declare()

    def test_declaration_creates_an_expense_at_the_rate(self):
        wizard, action = self._declare(self.user_1, 120.0)
        self.assertEqual(wizard.amount, 30.0)
        expense = self.env["hr.expense"].browse(action["res_id"])
        self.assertEqual(expense.employee_id, self.user_1.employee_id)
        self.assertEqual(expense.quantity, 120.0)
        self.assertEqual(expense.price_unit, 0.25)
        self.assertAlmostEqual(expense.total_amount_currency, 30.0)
        self.assertEqual(expense.ev_home_month, date(2026, 11, 1))
        self.assertEqual(expense.state, "draft")

    def test_one_declaration_per_month(self):
        self._declare(self.user_1, 50.0)
        with self.assertRaises(UserError):
            self._declare(self.user_1, 10.0)
        self._declare(self.user_1, 10.0, month=date(2026, 12, 1))
        self._declare(self.user_2, 10.0)

    def test_module_update_keeps_the_home_rate(self):
        data = self.env["ir.model.data"].search([("module", "=", "ev_charging_hr_expense"), ("name", "=", "product_home_charging")])
        self.assertTrue(data.noupdate, "Updating the module must not reset the rate set in the settings")
