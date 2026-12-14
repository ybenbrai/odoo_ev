from odoo import api, fields, models
from odoo.exceptions import AccessError

MANAGER_GROUP = "ev_charging.ev_charging_group_manager"


class ResUsers(models.Model):
    _inherit = "res.users"

    ev_card_rfid = fields.Char("Charge Card RFID", copy=False, groups=MANAGER_GROUP)
    ev_my_card_rfid = fields.Char(
        "My Charge Card",
        compute="_compute_ev_my_card_rfid",
        inverse="_inverse_ev_my_card_rfid",
        help="RFID of your charge card. Only you and the Charging administrators can see it.",
    )

    ev_allowed_location_ids = fields.Many2many(
        "hr.work.location",
        "ev_charging_user_location_rel",
        "user_id",
        "location_id",
        string="Can Also Charge At",
        groups=MANAGER_GROUP,
        help="Extra locations where this person can charge when charging is restricted to the own work location.",
    )

    _ev_card_rfid_unique = models.UniqueIndex(
        "(ev_card_rfid) WHERE ev_card_rfid IS NOT NULL",
        "This charge card is already registered on another user.",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["ev_my_card_rfid"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ["ev_my_card_rfid"]

    @api.depends_context("uid")
    def _compute_ev_my_card_rfid(self):
        is_manager = self.env.user.has_group(MANAGER_GROUP)
        for user in self:
            user.ev_my_card_rfid = user.sudo().ev_card_rfid if is_manager or user == self.env.user else False

    def _inverse_ev_my_card_rfid(self):
        is_manager = self.env.user.has_group(MANAGER_GROUP)
        for user in self:
            if not is_manager and user != self.env.user:
                raise AccessError(self.env._("You can only change your own charge card."))
            user.sudo().ev_card_rfid = user.ev_my_card_rfid or False

    def _ev_can_charge_at(self, location):
        """Tell whether this user may charge and queue at ``location``, following the company policy."""
        self.ensure_one()
        user, location = self.sudo(), location.sudo()
        if location.company_id.ev_location_policy != "own":
            return True
        return (
            location == user.work_location_id
            or location.ev_open_to_all
            or location in user.ev_allowed_location_ids
        )

    def _ev_get_allowed_locations(self):
        """Return the locations with chargers where this user may charge."""
        self.ensure_one()
        locations = self.env["ev.charger"].search([]).location_id
        return locations.filtered(self._ev_can_charge_at)
