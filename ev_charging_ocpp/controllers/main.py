import hmac
import logging

from odoo import SUPERUSER_ID, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class EvChargingOcpp(http.Controller):

    @http.route(
        "/ev_charging/ocpp/<string:charge_point_id>",
        type="http", auth="public", methods=["POST"], csrf=False, save_session=False,
    )
    def ocpp_message(self, charge_point_id):
        """Receive one OCPP message forwarded by the bridge and return the payload of the answer."""
        token = request.env["ir.config_parameter"].sudo().get_param("ev_charging_ocpp.bridge_token")
        header = request.httprequest.headers.get("Authorization", "")
        if not token or not hmac.compare_digest(header, f"Bearer {token}"):
            return request.make_json_response({"error": "Unauthorized"}, status=401)
        data = request.get_json_data()
        if not isinstance(data, dict) or not isinstance(data.get("payload", {}), dict):
            return request.make_json_response({"error": "Bad request"}, status=400)
        charger = request.env["ev.charger"].with_user(SUPERUSER_ID).sudo().search([
            ("provider", "=", "ocpp"),
            ("ocpp_charge_point_id", "=", charge_point_id),
        ], limit=1)
        if not charger:
            _logger.warning("OCPP message from unknown charge point %s", charge_point_id)
            return request.make_json_response({"error": "Unknown charge point"}, status=404)
        answer = charger._ocpp_handle(str(data.get("action")), data.get("payload") or {})
        return request.make_json_response(answer)
