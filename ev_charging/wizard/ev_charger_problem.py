from odoo import fields, models


class EvChargerProblem(models.TransientModel):
    _name = "ev.charger.problem"
    _description = "Report a Charger Problem"

    charger_id = fields.Many2one("ev.charger", required=True)
    description = fields.Text("What Is Wrong?", required=True)

    def action_report(self):
        self.ensure_one()
        self.charger_id._report_problem(self.description)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Thanks for reporting"),
                "message": self.env._("%s is out of order until it is fixed.", self.charger_id.display_name),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
