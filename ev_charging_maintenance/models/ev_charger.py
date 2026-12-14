from markupsafe import Markup

from odoo import api, fields, models


class EvCharger(models.Model):
    _inherit = "ev.charger"

    equipment_id = fields.Many2one(
        "maintenance.equipment",
        string="Equipment",
        index="btree_not_null",
        help="Maintenance equipment of this charger: its team and technician handle the reported problems.",
    )
    maintenance_request_ids = fields.One2many("maintenance.request", "ev_charger_id", string="Maintenance Requests")
    maintenance_open_count = fields.Integer(compute="_compute_maintenance_open_count")

    @api.depends("maintenance_request_ids.stage_id.done", "maintenance_request_ids.archive")
    def _compute_maintenance_open_count(self):
        for charger in self:
            charger.maintenance_open_count = len(charger.sudo().maintenance_request_ids.filtered(
                lambda request: not request.stage_id.done and not request.archive,
            ))

    def _report_problem(self, description):
        super()._report_problem(description)
        # Create in the charger's company: its defaults (team, technician) must belong to it.
        charger = self.sudo().with_company(self.company_id)
        if not charger.equipment_id:
            charger.equipment_id = charger.env["maintenance.equipment"].create({
                "name": self.display_name,
                "company_id": self.company_id.id,
            })
        team = charger.env["maintenance.team"].search([("company_id", "in", [self.company_id.id, False])], limit=1)
        if not team:
            team = charger.env["maintenance.team"].create({"name": "Internal Maintenance", "company_id": self.company_id.id})
        charger.env["maintenance.request"].create({
            "name": self.env._("%s: problem reported", self.display_name),
            "description": Markup("<p>%s</p>") % description,
            "ev_charger_id": self.id,
            "equipment_id": charger.equipment_id.id,
            "maintenance_type": "corrective",
            "maintenance_team_id": team.id,
            "owner_user_id": self.env.user.id,
            "company_id": self.company_id.id,
        })

    def action_view_maintenance_requests(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Maintenance Requests"),
            "res_model": "maintenance.request",
            "view_mode": "list,kanban,form",
            "domain": [("ev_charger_id", "=", self.id)],
            "context": {"default_ev_charger_id": self.id, "default_equipment_id": self.equipment_id.id},
        }
