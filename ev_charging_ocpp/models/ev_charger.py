from datetime import datetime, timezone

from odoo import fields, models

ENERGY_MEASURAND = "Energy.Active.Import.Register"
STATUS_MAP = {
    "Charging": "charging",
    "SuspendedEV": "suspended",
    "SuspendedEVSE": "suspended",
}


class EvCharger(models.Model):
    """OCPP provider: the station state is pushed by the OCPP bridge (see ``_ocpp_handle``)."""
    _inherit = "ev.charger"

    provider = fields.Selection(selection_add=[("ocpp", "OCPP")], ondelete={"ocpp": "set default"})
    ocpp_charge_point_id = fields.Char(
        "Charge Point ID",
        copy=False,
        help="Identity of the station in OCPP: the last part of the URL it connects to.",
    )
    ocpp_status = fields.Char("OCPP Status", readonly=True)
    ocpp_last_seen = fields.Datetime("Last Message", readonly=True)
    ocpp_transaction_id = fields.Integer("OCPP Transaction", readonly=True, copy=False)
    ocpp_id_tag = fields.Char("OCPP Card", readonly=True, copy=False)
    ocpp_transaction_start = fields.Datetime("Transaction Start", readonly=True, copy=False)
    ocpp_meter_start = fields.Float("Meter at Start (Wh)", readonly=True, copy=False)
    ocpp_meter_value = fields.Float("Meter (Wh)", readonly=True, copy=False)

    _sql_constraints = [
        (
            "ocpp_charge_point_id_unique",
            "UNIQUE(ocpp_charge_point_id)",
            "Another charger already uses this charge point ID.",
        ),
        (
            "ocpp_charge_point_id_required",
            "CHECK(provider != 'ocpp' OR COALESCE(ocpp_charge_point_id, '') != '')",
            "An OCPP charger needs its charge point ID.",
        ),
    ]

    def _fetch_session(self):
        """Translate the state received from the station into the generic session format."""
        if self.provider != "ocpp":
            return super()._fetch_session()
        if not self.ocpp_transaction_id:
            return None
        return {
            "status": STATUS_MAP.get(self.ocpp_status, "unchanged"),
            "rfid": self.ocpp_id_tag,
            "start": self.ocpp_transaction_start,
            "start_reading": self.ocpp_meter_start / 1000,
            "current_reading": self.ocpp_meter_value / 1000,
        }

    def _ocpp_handle(self, action, payload):
        """Apply one OCPP 1.6 message sent by the station and return the payload of the answer."""
        self.ensure_one()
        now = fields.Datetime.now()
        vals = {"ocpp_last_seen": now}
        answer = {}
        accepted = {"idTagInfo": {"status": "Accepted"}}
        if action == "BootNotification":
            answer = {"status": "Accepted", "currentTime": self._ocpp_time(now), "interval": 300}
        elif action == "Heartbeat":
            answer = {"currentTime": self._ocpp_time(now)}
        elif action == "Authorize":
            answer = accepted
        elif action == "StatusNotification":
            if payload.get("connectorId"):
                vals["ocpp_status"] = payload.get("status")
        elif action == "StartTransaction":
            transaction_id = int(self.env["ir.sequence"].sudo().next_by_code("ev_charging_ocpp.transaction"))
            vals.update({
                "ocpp_transaction_id": transaction_id,
                "ocpp_id_tag": payload.get("idTag") or False,
                "ocpp_transaction_start": self._ocpp_parse_time(payload.get("timestamp")) or now,
                "ocpp_meter_start": float(payload.get("meterStart") or 0),
                "ocpp_meter_value": float(payload.get("meterStart") or 0),
                "ocpp_status": "Charging",
            })
            answer = {**accepted, "transactionId": transaction_id}
        elif action == "MeterValues":
            energy = self._ocpp_read_energy(payload.get("meterValue") or [])
            if energy is not None and self.ocpp_transaction_id:
                vals["ocpp_meter_value"] = energy
        elif action == "StopTransaction":
            if payload.get("meterStop") is not None and self.ocpp_transaction_id:
                self.ocpp_meter_value = float(payload["meterStop"])
                self._apply_session(self._fetch_session())
            vals.update({"ocpp_transaction_id": 0, "ocpp_id_tag": False, "ocpp_transaction_start": False})
            answer = accepted
        self.write(vals)
        if action in ("StatusNotification", "StartTransaction", "MeterValues", "StopTransaction"):
            self._apply_session(self._fetch_session())
            self.env["ev.charger"]._dispatch()
        return answer

    def _ocpp_read_energy(self, meter_values):
        """Return the last energy register reading of ``meter_values``, in Wh."""
        energy = None
        for meter_value in meter_values:
            for sample in meter_value.get("sampledValue") or []:
                if sample.get("measurand", ENERGY_MEASURAND) != ENERGY_MEASURAND:
                    continue
                try:
                    value = float(sample["value"])
                except (KeyError, TypeError, ValueError):
                    continue
                energy = value * 1000 if sample.get("unit") == "kWh" else value
        return energy

    def _ocpp_time(self, value):
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _ocpp_parse_time(self, value):
        if not value:
            return False
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return False
        if moment.tzinfo:
            moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
        return moment.replace(microsecond=0)

    def _end_session_vals(self):
        return {**super()._end_session_vals(), "ocpp_meter_start": 0.0, "ocpp_meter_value": 0.0}
