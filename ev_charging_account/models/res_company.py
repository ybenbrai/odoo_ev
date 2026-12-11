from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ev_billing_policy = fields.Selection(
        selection_add=[("invoice", "Invoice the sessions")],
        ondelete={"invoice": "set default"},
    )
    ev_invoice_product_id = fields.Many2one(
        "product.product",
        string="Charging Product",
        help="Product used on the charging invoice lines: its taxes and income account apply. "
        "The price per kWh comes from the charging settings.",
    )
    ev_invoice_monthly = fields.Boolean(
        "Invoice Every Month",
        help="Invoice the sessions of the previous month automatically on the first day of each month.",
    )
