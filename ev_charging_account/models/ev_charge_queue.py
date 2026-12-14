import logging

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)

MANAGER_GROUP = "ev_charging.ev_charging_group_manager"


class EvChargeQueue(models.Model):
    _inherit = "ev.charge.queue"

    billing_policy = fields.Selection(selection_add=[("invoice", "Invoice the sessions")], ondelete={"invoice": "set null"})
    invoice_line_id = fields.Many2one("account.move.line", copy=False, index="btree_not_null", readonly=True)
    invoice_id = fields.Many2one(related="invoice_line_id.move_id", string="Invoice")

    def action_create_invoices(self):
        """Invoice the selected sessions that are not invoiced yet (Charging administrators)."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._("Only Charging administrators can invoice charging sessions."))
        self.env["account.move"].check_access("create")
        invoices = self.sudo()._ev_create_invoices()
        if not invoices:
            raise UserError(self.env._("There is nothing to invoice in the selected sessions."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Charging Invoices"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", invoices.ids)],
        }

    def _ev_get_invoiceable(self):
        return self.filtered(lambda entry: (
            entry.state == "done"
            and entry.cost > 0
            and not entry.invoice_line_id
            and entry.billing_policy == "invoice"
        ))

    def _ev_get_invoice_partner(self):
        self.ensure_one()
        return self.user_id.sudo().ev_invoice_partner_id or self.user_id.partner_id

    def _ev_create_invoices(self):
        """Create one draft customer invoice per company and customer, with a line per session."""
        sessions = self._ev_get_invoiceable()
        invoices = self.env["account.move"]
        groups = sessions.grouped(lambda entry: (entry.company_id, entry._ev_get_invoice_partner()))
        for (company, partner), group in groups.items():
            product = company.ev_invoice_product_id or self.env.ref("ev_charging_account.product_ev_charging")
            group = group.sorted("started_at")
            invoice = self.env["account.move"].with_company(company).create({
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "company_id": company.id,
                "invoice_origin": self.env._("Charging"),
                "invoice_line_ids": [
                    Command.create({
                        "product_id": product.id,
                        "name": entry._ev_get_invoice_line_name(),
                        "quantity": entry.energy_kwh,
                        "price_unit": entry.price_per_kwh,
                    })
                    for entry in group
                ],
            })
            for entry, line in zip(group, invoice.invoice_line_ids, strict=True):
                entry.invoice_line_id = line
            invoices |= invoice
        return invoices

    def _ev_get_invoice_line_name(self):
        self.ensure_one()
        start = fields.Datetime.context_timestamp(self, self.started_at) if self.started_at else False
        return self.env._(
            "%(charger)s, %(date)s (%(user)s): %(energy)s kWh",
            charger=self.charger_id.display_name or self.location_id.name,
            date=start.strftime("%Y-%m-%d %H:%M") if start else "",
            user=self.user_id.name,
            energy=f"{self.energy_kwh:.2f}",
        )

    @api.model
    def _cron_create_invoices(self):
        """Invoice the sessions of the previous months for the companies that invoice every month."""
        month_start = fields.Date.today().replace(day=1)
        sessions = self.sudo().search([
            ("state", "=", "done"),
            ("invoice_line_id", "=", False),
            ("cost", ">", 0),
            ("ended_at", "<", fields.Datetime.to_datetime(month_start)),
            ("billing_policy", "=", "invoice"),
            ("company_id.ev_invoice_monthly", "=", True),
        ])
        for company, company_sessions in sessions.grouped("company_id").items():
            try:
                with self.env.cr.savepoint():
                    company_sessions._ev_create_invoices()
            except (UserError, ValidationError):
                _logger.exception("Charging: the monthly invoices of %s could not be created", company.name)
