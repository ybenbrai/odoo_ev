"""OCPP 1.6-J bridge between charging stations and Odoo.

Odoo cannot host the WebSocket the stations connect to, so this small service does:
each station connects to ws://<host>:<port>/<charge point id>, and every message it
sends is forwarded to Odoo, whose answer goes back to the station.

    pip install websockets
    EV_CHARGING_OCPP_TOKEN=<token from the Charging settings> \\
        python ocpp_bridge.py --odoo-url https://mycompany.odoo.com --port 9000

Run it behind a TLS proxy (wss://) when the stations reach it over the internet.
"""

import argparse
import asyncio
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

CALL, CALLRESULT, CALLERROR = 2, 3, 4

_logger = logging.getLogger("ocpp_bridge")


def handle_frame(text, forward):
    """Answer one OCPP-J frame sent by a station; ``forward(action, payload)`` asks Odoo.

    Return the frame to send back, or None when the frame needs no answer.
    """
    try:
        message = json.loads(text)
    except ValueError:
        return None
    if not isinstance(message, list) or len(message) != 4 or message[0] != CALL:
        return None
    _message_type, unique_id, action, payload = message
    try:
        result = forward(action, payload if isinstance(payload, dict) else {})
    except Exception as error:  # noqa: BLE001 - any failure must reach the station as a CALLERROR
        _logger.warning("%s failed: %s", action, error)
        return json.dumps([CALLERROR, unique_id, "InternalError", str(error), {}])
    return json.dumps([CALLRESULT, unique_id, result])


def make_forwarder(odoo_url, token, charge_point_id, timeout=20):
    """Return a function posting one message of ``charge_point_id`` to Odoo."""
    url = f"{odoo_url.rstrip('/')}/ev_charging/ocpp/{urllib.parse.quote(charge_point_id, safe='')}"

    def forward(action, payload):
        request = urllib.request.Request(
            url,
            data=json.dumps({"action": action, "payload": payload}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"{}")

    return forward


def charge_point_id_from_path(path):
    return urllib.parse.unquote(urllib.parse.urlsplit(path).path.rstrip("/").rsplit("/", 1)[-1])


async def serve(host, port, odoo_url, token):
    import websockets  # noqa: PLC0415 - only the running bridge needs it, not its tests

    async def handler(websocket):
        path = websocket.request.path if hasattr(websocket, "request") else websocket.path
        charge_point_id = charge_point_id_from_path(path)
        if not charge_point_id:
            await websocket.close(code=1008, reason="Missing charge point id")
            return
        _logger.info("Station %s connected", charge_point_id)
        forward = make_forwarder(odoo_url, token, charge_point_id)
        try:
            async for text in websocket:
                reply = await asyncio.to_thread(handle_frame, text, forward)
                if reply:
                    await websocket.send(reply)
        finally:
            _logger.info("Station %s disconnected", charge_point_id)

    async with websockets.serve(handler, host, port, subprotocols=["ocpp1.6"]):
        _logger.info("OCPP bridge listening on %s:%s, forwarding to %s", host, port, odoo_url)
        await asyncio.Future()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--odoo-url", required=True, help="Base URL of the Odoo database")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args()
    token = os.environ.get("EV_CHARGING_OCPP_TOKEN")
    if not token:
        parser.error("set EV_CHARGING_OCPP_TOKEN to the bridge token of the Charging settings")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(serve(args.host, args.port, args.odoo_url, token))


if __name__ == "__main__":
    main()
