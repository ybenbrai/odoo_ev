from odoo.tests import TransactionCase, new_test_user


class EvChargingCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.location_a, cls.location_b = cls.env["hr.work.location"].create([
            {"name": "Office A", "address_id": cls.env.company.partner_id.id},
            {"name": "Office B", "address_id": cls.env.company.partner_id.id},
        ])
        cls.charger_a = cls.env["ev.charger"].create({"name": "A1", "location_id": cls.location_a.id})
        cls.charger_b = cls.env["ev.charger"].create({"name": "B1", "location_id": cls.location_b.id})
        cls.user_1, cls.user_2, cls.user_3 = (
            new_test_user(cls.env, login=f"ev_user_{i}", groups="base.group_user") for i in (1, 2, 3)
        )
        cls.env["hr.employee"].create([
            {"name": user.name, "user_id": user.id, "work_location_id": cls.location_a.id}
            for user in (cls.user_1, cls.user_2, cls.user_3)
        ])
        cls.Queue = cls.env["ev.charge.queue"]

    def assertNotified(self, user, text=""):
        """Check that ``user`` got a personal notice (email or in Odoo) containing ``text``."""
        notices = self.env["mail.message"].search([
            ("model", "=", "ev.charger"),
            ("message_type", "=", "user_notification"),
            ("partner_ids", "in", user.partner_id.ids),
        ])
        self.assertTrue(notices.filtered(lambda notice: text in str(notice.body)), f"{user.name} was not notified")

    def assertLogged(self, location, text):
        """Check that the last note logged on the chargers of ``location`` contains ``text``."""
        note = self.env["mail.message"].search([
            ("model", "=", "ev.charger"),
            ("res_id", "in", location.ev_charger_ids.ids),
            ("message_type", "=", "comment"),
            ("subtype_id", "=", self.env.ref("mail.mt_note").id),
        ], order="id desc", limit=1)
        self.assertIn(text, str(note.body))

    def join(self, user, location=None):
        self.Queue.with_user(user).action_join(location.id if location else False)
        return self.Queue.search([("user_id", "=", user.id)], order="id desc", limit=1)
