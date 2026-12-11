from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_home_rate = fields.Float(
        "Home Charging Rate per kWh",
        digits=(16, 4),
        compute="_compute_ev_home_rate",
        inverse="_inverse_ev_home_rate",
        help="Reimbursement per kWh charged at home. It is the cost of the Home EV Charging expense product.",
    )

    @api.depends("company_id")
    def _compute_ev_home_rate(self):
        product = self.env.ref("ev_charging_hr_expense.product_home_charging", raise_if_not_found=False)
        for settings in self:
            settings.ev_home_rate = product.with_company(settings.company_id).standard_price if product else 0.0

    def _inverse_ev_home_rate(self):
        product = self.env.ref("ev_charging_hr_expense.product_home_charging", raise_if_not_found=False)
        for settings in self:
            if product:
                product.with_company(settings.company_id).sudo().standard_price = settings.ev_home_rate
