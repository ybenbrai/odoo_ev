from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestEvChargingUi(HttpCase):

    def test_banner_tour(self):
        location = self.env["hr.work.location"].create({
            "name": "Tour Office",
            "address_id": self.env.company.partner_id.id,
        })
        charger = self.env["ev.charger"].create({"name": "Tour Charger", "location_id": location.id})
        driver = new_test_user(self.env, login="ev_tour_driver", groups="base.group_user")
        charger.with_user(driver).action_start_charging()
        user = new_test_user(self.env, login="ev_tour_user", groups="base.group_user")
        self.env["hr.employee"].create({"name": user.name, "user_id": user.id, "work_location_id": location.id})
        self.start_tour("/web#action=ev_charging.ev_charger_action", "ev_charging_banner_tour", login="ev_tour_user")

    def test_map_tour(self):
        location = self.env["hr.work.location"].create({
            "name": "Map Office",
            "address_id": self.env.company.partner_id.id,
        })
        charger = self.env["ev.charger"].create({"name": "Tour Charger", "location_id": location.id})
        driver = new_test_user(self.env, login="ev_map_driver", groups="base.group_user")
        charger.with_user(driver).action_start_charging()
        user = new_test_user(self.env, login="ev_map_user", groups="base.group_user")
        self.env["hr.employee"].create({"name": user.name, "user_id": user.id, "work_location_id": location.id})
        self.start_tour("/web#action=ev_charging.ev_charging_map_action", "ev_charging_map_tour", login="ev_map_user")
