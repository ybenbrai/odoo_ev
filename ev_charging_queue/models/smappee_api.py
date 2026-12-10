import logging
import time

import requests

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

BASE_URL = "https://app1pub.smappee.net/dev"
PARAM = "ev_charging_queue.%s"


class EvSmappeeApi(models.AbstractModel):
    _name = "ev.smappee.api"
    _description = "Smappee API client"

    @api.model
    def _param(self, key, default=None):
        return self.env["ir.config_parameter"].sudo().get_param(PARAM % key, default)

    @api.model
    def _is_configured(self):
        return all(self._param(k) for k in ("smappee_client_id", "smappee_client_secret", "smappee_username", "smappee_password"))

    @api.model
    def _get_token(self):
        icp = self.env["ir.config_parameter"].sudo()
        token = self._param("smappee_token")
        if token and time.time() < float(self._param("smappee_token_expiry") or 0) - 60:
            return token
        data = {
            "grant_type": "password",
            "client_id": self._param("smappee_client_id"),
            "client_secret": self._param("smappee_client_secret"),
            "username": self._param("smappee_username"),
            "password": self._param("smappee_password"),
        }
        resp = None
        for version in ("v3", "v1"):
            resp = requests.post(f"{BASE_URL}/{version}/oauth2/token", data=data, timeout=15)
            if resp.status_code != 404:
                break
        if not resp.ok:
            raise UserError(self.env._("Smappee authentication failed (%s): %s", resp.status_code, resp.text[:200]))
        payload = resp.json()
        icp.set_param(PARAM % "smappee_token", payload["access_token"])
        icp.set_param(PARAM % "smappee_token_expiry", time.time() + int(payload.get("expires_in", 3600)))
        return payload["access_token"]

    @api.model
    def _get_active_session(self, serial_number):
        now_ms = int(time.time() * 1000)
        resp = requests.get(
            f"{BASE_URL}/v3/chargingstations/{serial_number}/sessions",
            params={"range": f"{now_ms - 24 * 3600 * 1000},{now_ms + 60000}", "active": "true"},
            headers={"Authorization": f"Bearer {self._get_token()}"},
            timeout=15,
        )
        if resp.status_code == 401:
            self.env["ir.config_parameter"].sudo().set_param(PARAM % "smappee_token", False)
        resp.raise_for_status()
        sessions = resp.json() or []
        if isinstance(sessions, dict):
            sessions = sessions.get("sessions", [sessions])
        sessions = [s for s in sessions if s.get("status") != "STOPPED"]
        return max(sessions, key=lambda s: s.get("from") or 0) if sessions else None
