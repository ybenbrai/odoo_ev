from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ev_location_policy = fields.Selection(related="company_id.ev_location_policy", readonly=False)
    ev_max_queues = fields.Integer(related="company_id.ev_max_queues", readonly=False)
    ev_price_per_kwh = fields.Float(related="company_id.ev_price_per_kwh", readonly=False)
    ev_billing_policy = fields.Selection(related="company_id.ev_billing_policy", readonly=False)
    group_ev_charging_cost = fields.Boolean(
        "Energy Costs",
        implied_group="ev_charging.group_ev_charging_cost",
        group="base.group_user",
    )
    group_ev_charging_sustainability = fields.Boolean(
        "Sustainability",
        implied_group="ev_charging.group_ev_charging_sustainability",
        group="base.group_user",
    )
    ev_co2_fossil_g_km = fields.Float(related="company_id.ev_co2_fossil_g_km", readonly=False)
    ev_co2_grid_g_kwh = fields.Float(related="company_id.ev_co2_grid_g_kwh", readonly=False)
    ev_consumption_kwh_100km = fields.Float(related="company_id.ev_consumption_kwh_100km", readonly=False)
    module_ev_charging_smappee = fields.Boolean("Smappee Chargers")
    module_ev_charging_ocpp = fields.Boolean("OCPP Chargers")
    module_ev_charging_fleet = fields.Boolean("Company Cars")
    module_ev_charging_account = fields.Boolean("Invoicing")
    module_ev_charging_hr_payroll = fields.Boolean("Payroll")
    module_ev_charging_hr_expense = fields.Boolean("Home Charging")
    module_ev_charging_maintenance = fields.Boolean("Maintenance")
    module_ev_charging_hr_holidays = fields.Boolean("Time Off")
    ev_claim_timeout = fields.Integer(
        "Minutes to Plug In", default=10, config_parameter="ev_charging.claim_timeout")
    ev_leaving_delay = fields.Integer(
        "Leaving Delay (min)", default=2, config_parameter="ev_charging.leaving_delay")
    ev_full_reminder = fields.Integer(
        "Car Full Reminder (min)", default=15, config_parameter="ev_charging.full_reminder")
    ev_booking_max_hours = fields.Integer(
        "Longest Booking (h)", default=4, config_parameter="ev_charging.booking_max_hours")
    ev_booking_hold = fields.Integer(
        "Keep Free Before a Booking (min)", default=30, config_parameter="ev_charging.booking_hold")

    @api.constrains(
        "ev_claim_timeout", "ev_full_reminder", "ev_leaving_delay", "ev_max_queues", "ev_booking_max_hours",
    )
    def _check_ev_minutes(self):
        for settings in self:
            values = (
                settings.ev_claim_timeout, settings.ev_full_reminder, settings.ev_leaving_delay,
                settings.ev_max_queues, settings.ev_booking_max_hours,
            )
            if min(values) < 1:
                raise ValidationError(self.env._("EV charging delays and the max queues must be at least 1."))
