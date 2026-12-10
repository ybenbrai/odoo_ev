from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEvChargingDemo(TransactionCase):

    def setUp(self):
        super().setUp()
        self.gr1 = self.env.ref("ev_charging.ev_demo_location_gr1", raise_if_not_found=False)
        if not self.gr1:
            self.skipTest("Demo data not installed")

    def test_demo_data_consistent(self):
        Queue = self.env["ev.charge.queue"]
        busy = self.env["ev.charger"].search([("state", "in", ("charging", "full"))])
        self.assertEqual(len(busy), 4)
        for charger in busy:
            entry = Queue.search([("charger_id", "=", charger.id), ("state", "=", "charging")])
            self.assertEqual(entry.user_id, charger.user_id, "each busy charger has its charging entry")
        self.assertFalse(self.gr1.ev_charger_ids.filtered(lambda c: c.state == "free"))
        waiting = Queue.search([("location_id", "=", self.gr1.id), ("state", "=", "waiting")])
        self.assertEqual(waiting.mapped("position"), [1, 2])
        self.assertGreater(Queue.search_count([("state", "=", "done")]), 50)
        self.env["ev.charger"]._cron_sync()
        self.assertEqual(waiting.mapped("state"), ["waiting", "waiting"], "nothing to dispatch at GR1")

    def test_demo_user_banner(self):
        status = self.env["ev.charge.queue"].with_user(self.env.ref("base.user_demo")).get_my_status()
        self.assertEqual(status["type"], "waiting")
        self.assertEqual(status["position"], 2)
        self.assertGreater(status["wait_minutes"], 0)
