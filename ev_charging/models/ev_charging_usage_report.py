from odoo import fields, models, tools

WEEKDAYS = [
    ("1", "Monday"),
    ("2", "Tuesday"),
    ("3", "Wednesday"),
    ("4", "Thursday"),
    ("5", "Friday"),
    ("6", "Saturday"),
    ("7", "Sunday"),
]


class EvChargingUsageReport(models.Model):
    """How busy each charger is, hour by hour, over the last 90 days.

    One row per charger and hour, idle hours included, so averages give the real occupancy.
    Hours and days are in the timezone of the company address (UTC when it has none).
    """
    _name = "ev.charging.usage.report"
    _description = "Charger Usage"
    _auto = False
    _order = "hour_start desc"

    charger_id = fields.Many2one("ev.charger", string="Charger", readonly=True)
    location_id = fields.Many2one("hr.work.location", string="Location", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    hour_start = fields.Datetime("Hour", readonly=True)
    date = fields.Date(readonly=True)
    hour_of_day = fields.Integer("Hour of Day", readonly=True, group_operator=False)
    weekday = fields.Selection(WEEKDAYS, string="Day of Week", readonly=True)
    busy_hours = fields.Float("Charging Hours", readonly=True, digits=(16, 2))
    occupancy = fields.Float("Occupancy (%)", readonly=True, group_operator="avg", digits=(16, 1))
    sessions = fields.Integer("Sessions Started", readonly=True)
    booked = fields.Boolean("Booked", readonly=True, group_operator=False)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH hours AS (
                    SELECT generate_series(
                        date_trunc('hour', (now() AT TIME ZONE 'UTC') - interval '90 days'),
                        date_trunc('hour', now() AT TIME ZONE 'UTC'),
                        interval '1 hour'
                    ) AS hour_start
                ),
                grid AS (
                    SELECT c.id AS charger_id, c.location_id, c.company_id, h.hour_start,
                           h.hour_start AT TIME ZONE 'UTC' AT TIME ZONE COALESCE(NULLIF(p.tz, ''), 'UTC') AS local_hour
                      FROM ev_charger c
                      JOIN res_company co ON co.id = c.company_id
                      JOIN res_partner p ON p.id = co.partner_id
                     CROSS JOIN hours h
                     WHERE c.active
                )
                SELECT row_number() OVER (ORDER BY g.charger_id, g.hour_start) AS id,
                       g.charger_id, g.location_id, g.company_id, g.hour_start,
                       g.local_hour::date AS date,
                       EXTRACT(hour FROM g.local_hour)::int AS hour_of_day,
                       EXTRACT(isodow FROM g.local_hour)::int::varchar AS weekday,
                       COALESCE(u.minutes, 0) / 60.0 AS busy_hours,
                       LEAST(COALESCE(u.minutes, 0), 60) * 100 / 60.0 AS occupancy,
                       COALESCE(u.started, 0) AS sessions,
                       EXISTS (
                           SELECT 1 FROM ev_charger_booking b
                            WHERE b.charger_id = g.charger_id
                              AND b.state IN ('booked', 'started', 'done')
                              AND b.start_at < g.hour_start + interval '1 hour'
                              AND b.end_at > g.hour_start
                       ) AS booked
                  FROM grid g
                  LEFT JOIN LATERAL (
                      SELECT SUM(EXTRACT(epoch FROM
                                 LEAST(COALESCE(q.ended_at, now() AT TIME ZONE 'UTC'), g.hour_start + interval '1 hour')
                                 - GREATEST(q.started_at, g.hour_start)
                             )) / 60 AS minutes,
                             COUNT(*) FILTER (WHERE q.started_at >= g.hour_start) AS started
                        FROM ev_charge_queue q
                       WHERE q.charger_id = g.charger_id
                         AND q.started_at IS NOT NULL
                         AND q.started_at < g.hour_start + interval '1 hour'
                         AND COALESCE(q.ended_at, now() AT TIME ZONE 'UTC') > g.hour_start
                  ) u ON TRUE
            )
        """)
