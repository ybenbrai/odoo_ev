from datetime import UTC, datetime

from odoo import fields, models

STATUS_MAP = {
    "INITIAL": "charging",
    "STARTED": "charging",
    "CHARGING": "charging",
    "SUSPENDED": "suspended",
}


class EvCharger(models.Model):
    """Smappee provider: sessions are read from the Smappee cloud."""
    _inherit = "ev.charger"

    provider = fields.Selection(selection_add=[("smappee", "Smappee")], ondelete={"smappee": "set default"})
    smappee_serial_number = fields.Char("Smappee Serial Number", copy=False)
    smappee_status = fields.Char("Smappee Status", readonly=True)

    _sql_constraints = [
        (
            "smappee_serial_required",
            "CHECK(provider != 'smappee' OR COALESCE(smappee_serial_number, '') != '')",
            "A Smappee charger needs its serial number.",
        ),
    ]

    def _fetch_session(self):
        """Translate the active Smappee session into the generic session format."""
        if self.provider != "smappee":
            return super()._fetch_session()
        raw = self.env["ev.smappee.api"]._get_active_session(self.smappee_serial_number)
        self.smappee_status = raw.get("status") if raw else False
        if not raw:
            return None
        start = raw.get("from")
        return {
            "status": STATUS_MAP.get(raw.get("status"), "unchanged"),
            "rfid": raw.get("rfid"),
            "start": datetime.fromtimestamp(start / 1000, tz=UTC).replace(tzinfo=None)
            if isinstance(start, (int, float))
            else None,
            "start_reading": raw.get("startReading"),
            "current_reading": raw.get("stopReading"),
        }

    def _end_session_vals(self):
        return {**super()._end_session_vals(), "smappee_status": False}
