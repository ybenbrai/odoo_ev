from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    ev_rfid = fields.Char("Modalizy card RFID", copy=False, user_writeable=True)
