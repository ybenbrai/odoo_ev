from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    ev_invoice_partner_id = fields.Many2one(
        "res.partner",
        string="Invoice Charging To",
        groups="ev_charging.ev_charging_group_manager",
        help="Customer of this person's charging invoices, e.g. their employer when they work for a partner company. "
        "Leave empty to invoice the person.",
    )
