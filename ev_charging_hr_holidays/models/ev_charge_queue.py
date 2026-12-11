from odoo import api, models


class EvChargeQueue(models.Model):
    _inherit = "ev.charge.queue"

    @api.model
    def _next_waiting(self, location):
        """Skip and release the places of people on time off, when the company asks for it."""
        entry = super()._next_waiting(location)
        while entry and entry.company_id.ev_skip_absent and entry._ev_is_absent():
            entry.write({"state": "cancelled"})
            entry._ev_notify_absent()
            entry = super()._next_waiting(location)
        return entry

    def _ev_is_absent(self):
        self.ensure_one()
        employees = self.user_id.sudo().employee_ids.filtered(lambda employee: employee.company_id == self.company_id)
        return bool(employees) and all(employees.mapped("is_absent"))

    def _ev_notify_absent(self):
        self.ensure_one()
        charger = self.env["ev.charger"].sudo().search([("location_id", "=", self.location_id.id)], limit=1)
        if charger:
            charger.message_notify(
                partner_ids=self.user_id.partner_id.ids,
                body=self.env._(
                    "You are on time off today, so your place in the %s charging queue was released.",
                    self.location_id.name,
                ),
                subject=self.env._("Charging: %s", self.location_id.name),
            )
