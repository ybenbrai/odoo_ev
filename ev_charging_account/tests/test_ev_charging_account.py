from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.ev_charging.tests.common import EvChargingCommon


@tagged("post_install", "-at_install")
class TestEvChargingAccount(EvChargingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"ev_billing_policy": "invoice", "ev_price_per_kwh": 0.40})
        cls.partner_company = cls.env["res.partner"].create({"name": "Neighbour Corp", "is_company": True})
        if not cls.env["account.journal"].search([("type", "=", "sale"), ("company_id", "=", cls.env.company.id)]):
            cls.skipTest(cls, "No chart of accounts on the test company")

    def _session(self, user, charger, kwh, ended_days_ago=0):
        charger.with_user(user).action_start_charging()
        charger.sudo().write({"start_reading": 0.0, "current_reading": kwh})
        charger.with_user(user).action_release()
        entry = self.Queue.search([("user_id", "=", user.id), ("state", "=", "done")], order="id desc", limit=1)
        if ended_days_ago:
            entry.ended_at = fields.Datetime.now() - timedelta(days=ended_days_ago)
        return entry

    def test_invoice_sessions_per_customer(self):
        self.user_2.ev_invoice_partner_id = self.partner_company
        first = self._session(self.user_1, self.charger_a, 10.0)
        second = self._session(self.user_1, self.charger_a, 5.0)
        other = self._session(self.user_2, self.charger_b, 20.0)
        action = (first | second | other).action_create_invoices()
        invoices = self.env["account.move"].search(action["domain"])
        self.assertEqual(len(invoices), 2, "One invoice per customer")
        mine = invoices.filtered(lambda invoice: invoice.partner_id == self.user_1.partner_id)
        self.assertEqual(mine.move_type, "out_invoice")
        self.assertEqual(mine.state, "draft")
        self.assertEqual(sorted(mine.invoice_line_ids.mapped("quantity")), [5.0, 10.0])
        self.assertEqual(set(mine.invoice_line_ids.mapped("price_unit")), {0.40})
        self.assertAlmostEqual(mine.amount_untaxed, 6.0)
        self.assertEqual(first.invoice_id, mine)
        self.assertEqual(other.invoice_id.partner_id, self.partner_company, "The user's invoice partner is invoiced")
        with self.assertRaises(UserError):
            first.action_create_invoices()

    def test_only_administrators_invoice(self):
        entry = self._session(self.user_1, self.charger_a, 10.0)
        with self.assertRaises(AccessError):
            entry.with_user(self.user_1).action_create_invoices()

    def test_invoicing_needs_invoicing_rights(self):
        entry = self._session(self.user_1, self.charger_a, 10.0)
        charging_admin = new_test_user(
            self.env, login="ev_admin_no_books", groups="base.group_user,ev_charging.ev_charging_group_manager",
        )
        with self.assertRaises(AccessError):
            entry.with_user(charging_admin).action_create_invoices()
        self.assertFalse(entry.invoice_id)

    def test_monthly_cron_goes_on_when_a_company_fails(self):
        other_company = self.env["res.company"].create({
            "name": "EV Broken Books", "ev_billing_policy": "invoice", "ev_invoice_monthly": True,
        })
        other_location = self.env["hr.work.location"].create({
            "name": "Broken Office", "address_id": other_company.partner_id.id, "company_id": other_company.id,
        })
        self.env.company.ev_invoice_monthly = True
        old = self._session(self.user_1, self.charger_a, 10.0, ended_days_ago=40)
        broken = self.Queue.create({
            "user_id": self.user_2.id,
            "location_id": other_location.id,
            "state": "done",
            "energy_kwh": 10.0,
            "price_per_kwh": 0.40,
            "started_at": fields.Datetime.now() - timedelta(days=41),
            "ended_at": fields.Datetime.now() - timedelta(days=40),
        })
        create_invoices = type(self.Queue)._ev_create_invoices

        def fail_for_other_company(sessions):
            if sessions.company_id == other_company:
                raise UserError("No sales journal")
            return create_invoices(sessions)

        with patch.object(type(self.Queue), "_ev_create_invoices", fail_for_other_company), \
                mute_logger("odoo.addons.ev_charging_account.models.ev_charge_queue"):
            self.Queue._cron_create_invoices()
        self.assertTrue(old.invoice_id, "The other companies are still invoiced")
        self.assertFalse(broken.invoice_line_id)

    def test_company_pays_means_no_invoice(self):
        self.env.company.ev_billing_policy = "company"
        entry = self._session(self.user_1, self.charger_a, 10.0)
        self.assertFalse(entry.sudo()._ev_create_invoices())

    def test_monthly_cron(self):
        self.env.company.ev_invoice_monthly = True
        old = self._session(self.user_1, self.charger_a, 10.0, ended_days_ago=40)
        recent = self._session(self.user_2, self.charger_b, 10.0)
        recent.ended_at = fields.Datetime.now().replace(day=1, hour=12)
        self.Queue._cron_create_invoices()
        self.assertTrue(old.invoice_id, "Sessions of the previous months are invoiced")
        self.assertFalse(recent.invoice_id, "Sessions of the current month wait for the next run")

    def test_changing_who_pays_does_not_bill_the_past(self):
        self.env.company.ev_billing_policy = "company"
        paid_by_company = self._session(self.user_1, self.charger_a, 10.0, ended_days_ago=40)
        self.assertEqual(paid_by_company.billing_policy, "company")
        self.env.company.write({"ev_billing_policy": "invoice", "ev_invoice_monthly": True})
        billable = self._session(self.user_1, self.charger_a, 5.0, ended_days_ago=40)
        self.Queue._cron_create_invoices()
        self.assertFalse(paid_by_company.invoice_id, "A session the company paid is never invoiced later")
        self.assertTrue(billable.invoice_id)

    def test_module_update_keeps_the_product(self):
        data = self.env["ir.model.data"].search([("module", "=", "ev_charging_account"), ("name", "=", "product_ev_charging")])
        self.assertTrue(data.noupdate)
