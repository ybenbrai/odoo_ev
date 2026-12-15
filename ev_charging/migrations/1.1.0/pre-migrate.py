from odoo.tools.sql import column_exists


def migrate(cr, version):
    if not column_exists(cr, "hr_work_location", "ev_channel_id"):
        return
    cr.execute("""
        UPDATE discuss_channel
           SET active = FALSE
         WHERE id IN (SELECT ev_channel_id FROM hr_work_location WHERE ev_channel_id IS NOT NULL)
    """)
