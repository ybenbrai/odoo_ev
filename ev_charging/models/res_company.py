from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ev_location_policy = fields.Selection(
        [
            ("any", "Any location"),
            ("own", "Own work location only"),
        ],
        string="Charging Access",
        default="any",
        required=True,
        help="Any location: employees can charge and queue at every office.\n"
        "Own work location only: employees use the chargers of their work location, plus the locations "
        "open to everyone and the extra locations allowed on their user.",
    )
    ev_max_queues = fields.Integer(
        "Max Queues per Person",
        default=1,
        help="In how many location queues one person can wait at the same time. "
        "Their other places are released as soon as they plug in somewhere.",
    )
    ev_price_per_kwh = fields.Float(
        "Energy Price per kWh",
        digits=(16, 4),
        help="Default price of one kWh, used to compute the cost of each session. "
        "Work locations can set their own price.",
    )
    ev_billing_policy = fields.Selection(
        [("company", "The company pays")],
        string="Who Pays",
        default="company",
        required=True,
        help="The company pays: costs are only tracked in the reporting. "
        "Other options appear when the related integrations are installed.",
    )
