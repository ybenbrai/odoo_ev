from datetime import datetime, time

from odoo import Command, fields, models


class HrPayslipInput(models.Model):
    _inherit = "hr.payslip.input"

    ev_charging = fields.Boolean(help="Input generated from the charging sessions of the employee.")


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    ev_charge_queue_ids = fields.One2many("ev.charge.queue", "payslip_id", string="Charging Sessions")

    def _compute_input_line_ids(self):
        super()._compute_input_line_ids()
        self._ev_sync_input_lines()

    def compute_sheet(self):
        self.filtered(lambda slip: slip.state == "draft")._ev_sync_input_lines()
        return super().compute_sheet()

    def action_payslip_done(self):
        for slip in self:
            if slip.input_line_ids.filtered("ev_charging"):
                slip._ev_get_sessions().payslip_id = slip
        return super().action_payslip_done()

    def _ev_get_input_type(self):
        """Return the company's charging deduction input when this payslip can receive it."""
        self.ensure_one()
        company = self.company_id
        input_type = company.ev_payroll_input_type_id
        if (company.ev_billing_policy != "payslip" or not input_type
                or (input_type.struct_ids and self.struct_id not in input_type.struct_ids)):
            return self.env["hr.payslip.input.type"]
        return input_type

    def _ev_get_sessions(self):
        """Return the finished, unpaid sessions of the employee up to the end of the period."""
        self.ensure_one()
        user = self.employee_id.user_id
        if not user or not self.date_to:
            return self.env["ev.charge.queue"]
        return self.env["ev.charge.queue"].sudo().search([
            ("user_id", "=", user.id),
            ("company_id", "=", self.company_id.id),
            ("state", "=", "done"),
            ("billing_policy", "=", "payslip"),
            ("cost", ">", 0),
            ("payslip_id", "=", False),
            ("ended_at", "<=", datetime.combine(self.date_to, time.max)),
        ])

    def _ev_sync_input_lines(self):
        for slip in self:
            if slip.state not in ("draft", "validated") or not slip.struct_id:
                continue
            current = slip.input_line_ids.filtered("ev_charging")
            input_type = slip._ev_get_input_type()
            amount = sum(slip._ev_get_sessions().mapped("cost")) if input_type else 0.0
            if not amount:
                if current:
                    slip.update({"input_line_ids": [Command.unlink(line.id) for line in current]})
                continue
            if slip.credit_note:
                amount = -amount
            vals = {"name": self.env._("Office EV charging"), "amount": amount, "input_type_id": input_type.id}
            if current:
                slip.update({"input_line_ids": [Command.update(current[0].id, vals)]
                             + [Command.unlink(line.id) for line in current[1:]]})
            else:
                slip.update({"input_line_ids": [Command.create({**vals, "ev_charging": True})]})
