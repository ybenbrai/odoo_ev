from odoo import fields, models


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    ev_charger_id = fields.Many2one("ev.charger", string="EV Charger", index="btree_not_null")

    def write(self, vals):
        res = super().write(vals)
        if vals.get("state") in ("done", "cancelled"):
            self._ev_back_in_service()
        return res

    def _ev_back_in_service(self):
        """Put the chargers back in the queue once none of their requests is open anymore."""
        chargers = self.ev_charger_id.sudo().filtered("out_of_order")
        fixed = chargers.filtered(lambda charger: not charger.maintenance_open_count)
        if fixed:
            fixed._set_back_in_service()
