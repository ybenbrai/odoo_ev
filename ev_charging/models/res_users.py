from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    ev_card_rfid = fields.Char("Charge Card RFID", copy=False, user_writeable=True)

    _ev_card_rfid_unique = models.UniqueIndex(
        "(ev_card_rfid) WHERE ev_card_rfid IS NOT NULL",
        "This charge card is already registered on another user.",
    )
