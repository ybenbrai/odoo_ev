import logging
import time

import requests

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

SMAPPEE_URL = "https://app1pub.smappee.net/dev"
PARAM_PREFIX = "ev_charging_smappee."
TIMEOUT = 15
SESSION_LOOKBACK_MS = 7 * 24 * 3600 * 1000


class EvSmappeeApi(models.AbstractModel):
    """Thin client for the public Smappee API v3 (OAuth password grant)."""
    _name = "ev.smappee.api"
    _description = "Smappee API Client"

    @api.model
    def _get_param(self, key):
        return self.env["ir.config_parameter"].sudo().get_param(PARAM_PREFIX + key) or ""

    @api.model
    def _set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(PARAM_PREFIX + key, value)

    @api.model
    def _is_configured(self):
        return all(self._get_param(key) for key in ("client_id", "client_secret", "username", "password"))

    @api.model
    def _get_token(self):
        """Return a valid access token, logging in again when the cached one expired."""
        token = self._get_param("token")
        if token and time.time() < float(self._get_param("token_expiry") or 0) - 60:
            return token
        if not self._is_configured():
            raise UserError(self.env._("Smappee credentials are missing in the Charging settings."))
        try:
            response = requests.post(f"{SMAPPEE_URL}/v3/oauth2/token", data={
                "grant_type": "password",
                "client_id": self._get_param("client_id"),
                "client_secret": self._get_param("client_secret"),
                "username": self._get_param("username"),
                "password": self._get_param("password"),
            }, timeout=TIMEOUT)
            response.raise_for_status()
            payload = response.json()
            token = payload["access_token"]
            expires_in = int(payload.get("expires_in", 3600))
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            raise UserError(self.env._("Smappee authentication failed: %s", e)) from e
        self._set_param("token", token)
        self._set_param("token_expiry", str(time.time() + expires_in))
        return token

    @api.model
    def _get_active_session(self, serial_number):
        """Return the raw active Smappee session of a charging station, or None."""
        now_ms = int(time.time() * 1000)
        url = f"{SMAPPEE_URL}/v3/chargingstations/{serial_number.strip()}/sessions"
        params = {"range": f"{now_ms - SESSION_LOOKBACK_MS},{now_ms + 60000}", "active": "true"}
        try:
            response = self._get_sessions_response(url, params)
            if response.status_code == 401:
                self._set_param("token", "")
                response = self._get_sessions_response(url, params)
            response.raise_for_status()
            sessions = response.json() or []
        except (requests.RequestException, ValueError) as e:
            raise UserError(self.env._(
                "Smappee request failed for %(serial)s: %(error)s", serial=serial_number, error=e,
            )) from e
        if isinstance(sessions, dict):
            sessions = sessions.get("sessions", [sessions] if "status" in sessions else [])
        if not isinstance(sessions, list):
            return None
        sessions = [s for s in sessions if isinstance(s, dict) and s.get("status") not in (None, "STOPPED")]
        return max(sessions, key=lambda s: s.get("from") if isinstance(s.get("from"), (int, float)) else 0, default=None)

    @api.model
    def _get_sessions_response(self, url, params):
        return requests.get(
            url,
            params=params,
            headers={"Authorization": f"Bearer {self._get_token()}"},
            timeout=TIMEOUT,
        )
