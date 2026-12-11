from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ev_skip_absent = fields.Boolean(
        "Skip People on Time Off",
        default=True,
        help="When a charger frees up, release the queue place of people on validated time off instead of calling them.",
    )
