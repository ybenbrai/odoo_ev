from odoo import fields, models


class HrExpense(models.Model):
    _inherit = "hr.expense"

    ev_home_month = fields.Date("Home Charging Month", readonly=True, copy=False, index="btree_not_null")
