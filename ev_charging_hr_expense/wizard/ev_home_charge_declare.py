from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.date_utils import end_of, start_of


class EvHomeChargeDeclare(models.TransientModel):
    _name = "ev.home.charge.declare"
    _description = "Declare Home Charging"

    month = fields.Date(required=True, default=lambda self: self._default_month())
    energy_kwh = fields.Float("Energy (kWh)", digits=(16, 2), required=True)
    meter_photo = fields.Binary("Meter Photo", help="Photo of the charger or meter display, attached to the expense.")
    meter_photo_name = fields.Char()
    rate = fields.Float("Rate per kWh", digits=(16, 4), compute="_compute_amount")
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    amount = fields.Monetary(compute="_compute_amount")

    @api.model
    def _default_month(self):
        return start_of(fields.Date.context_today(self) - relativedelta(months=1), "month")

    @api.depends("energy_kwh")
    def _compute_amount(self):
        product = self.env.ref("ev_charging_hr_expense.product_home_charging")
        for wizard in self:
            wizard.rate = product.with_company(self.env.company).standard_price
            wizard.amount = wizard.currency_id.round(wizard.rate * wizard.energy_kwh)

    def action_declare(self):
        """Create the expense of the month for the current employee and open it."""
        self.ensure_one()
        employee = self.env.user.employee_id
        if not employee:
            raise UserError(self.env._("You need an employee to declare home charging."))
        if self.energy_kwh <= 0:
            raise UserError(self.env._("Enter the energy charged at home, in kWh."))
        month = start_of(self.month, "month")
        if self.env["hr.expense"].search_count([
            ("employee_id", "=", employee.id),
            ("ev_home_month", "=", month),
            ("state", "!=", "refused"),
        ], limit=1):
            raise UserError(self.env._("Home charging is already declared for %s.", month.strftime("%B %Y")))
        product = self.env.ref("ev_charging_hr_expense.product_home_charging")
        expense = self.env["hr.expense"].create({
            "name": self.env._("Home charging %(month)s: %(energy)s kWh", month=month.strftime("%B %Y"), energy=f"{self.energy_kwh:.2f}"),
            "employee_id": employee.id,
            "product_id": product.id,
            "quantity": self.energy_kwh,
            "date": end_of(month, "month"),
            "payment_mode": "own_account",
            "ev_home_month": month,
        })
        if self.meter_photo:
            self.env["ir.attachment"].create({
                "name": self.meter_photo_name or "meter.jpg",
                "datas": self.meter_photo,
                "res_model": "hr.expense",
                "res_id": expense.id,
            })
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.expense",
            "res_id": expense.id,
            "view_mode": "form",
            "target": "current",
        }
