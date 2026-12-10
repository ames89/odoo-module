"""Receptor de avisos Walvy -> Odoo: POST /walvy/v1/events (servicio 3).

Orden fijo (contrato 2.2 y 5.5, guía paso 8):
  1. recepción activa y claves configuradas, si no 503 NOT_CONFIGURED
  2. límite de tamaño antes de leer
  3. firma: clave, reloj, HMAC sobre los bytes tal como llegaron -> 401
  4. anti-replay X-Request-Id persistente -> 401 REPLAYED_REQUEST
  5. recién ahora se parsea el JSON
  6. idempotencia por Idempotency-Key en walvy.inbox
  7. handler del event_type (services/event_handlers.HANDLERS)

Falla cerrado: mientras los handlers sean stubs responde 501 y no escribe
nada de negocio. auth="public" solo permite llegar al método; la
autorización real es la firma HMAC.
"""
import hashlib
import json
import logging

from odoo import http
from odoo.http import request

from ..services import errors, event_handlers, hmac_signer, secrets

_logger = logging.getLogger(__name__)

ROUTE = "/walvy/v1/events"


class WalvyEventsController(http.Controller):

    @http.route(ROUTE, type="http", auth="public", methods=["POST"],
                csrf=False, save_session=False)
    def receive_event(self, **kwargs):
        headers = request.httprequest.headers
        request_id = headers.get(hmac_signer.HEADER_REQUEST_ID)
        idem_key = headers.get(hmac_signer.HEADER_IDEMPOTENCY_KEY)
        params = request.env["ir.config_parameter"].sudo()

        def reply(status, body):
            return request.make_json_response(body, status=status)

        def fail(status, code, message="", retryable=False, **kw):
            return reply(status, errors.error_body(
                request_id, idem_key, code, message, retryable=retryable, **kw))

        # 1. configuración
        keys = secrets.get_inbound_keys()
        if not params.get_bool("walvy.inbound_enabled") or not keys:
            return fail(503, errors.NOT_CONFIGURED, "Recepción de avisos no habilitada", retryable=True)

        # 2. tamaño
        max_bytes = params.get_int("walvy.max_body_bytes", 1048576)
        if (request.httprequest.content_length or 0) > max_bytes:
            return fail(413, errors.PAYLOAD_TOO_LARGE)
        raw = request.httprequest.get_data(cache=True)
        if len(raw) > max_bytes:
            return fail(413, errors.PAYLOAD_TOO_LARGE)
        if request.httprequest.query_string:
            return fail(400, errors.INVALID_REQUEST, "Parámetros de consulta no permitidos")

        # 3. firma (sobre los bytes exactos, antes de parsear)
        try:
            key_id, request_id, _ts = hmac_signer.verify_request(
                headers, "POST", ROUTE, raw, keys,
                window_seconds=params.get_int("walvy.timestamp_window", 300))
        except hmac_signer.SignatureError as exc:
            _logger.warning("Walvy aviso rechazado: %s (request_id=%s)", exc.code, request_id)
            return fail(401, exc.code)

        # 4. anti-replay
        if not request.env["walvy.request.nonce"].sudo()._register_request_id(request_id, key_id):
            return fail(401, errors.REPLAYED_REQUEST)

        # 5. JSON
        if not idem_key:
            return fail(400, errors.INVALID_REQUEST, "Falta Idempotency-Key")
        try:
            payload = json.loads(raw.decode("utf-8"))
            assert isinstance(payload, dict)
        except (ValueError, AssertionError, UnicodeDecodeError):
            return fail(400, errors.INVALID_REQUEST, "Cuerpo JSON inválido")
        event_type = payload.get("event_type")
        handler = event_handlers.HANDLERS.get(event_type)
        if not handler:
            return fail(400, errors.UNKNOWN_EVENT_TYPE)

        # 6. idempotencia
        Inbox = request.env["walvy.inbox"].sudo()
        body_hash = hashlib.sha256(raw).hexdigest()
        existing = Inbox.search([("idempotency_key", "=", idem_key)], limit=1)
        if existing:
            if existing.body_hash != body_hash:
                return fail(409, errors.IDEMPOTENCY_CONFLICT)
            if existing.state == "processing":
                return fail(409, errors.REQUEST_IN_PROGRESS, retryable=True)
            original = json.loads(existing.response_body or "{}")
            original.update(request_id=request_id, replayed=True)
            return reply(existing.http_status or 200, original)

        # 7. handler (paquete Avisos). TODO paquete 3: reservar la clave con
        # INSERT ... ON CONFLICT para carreras concurrentes y usar el usuario
        # de servicio (walvy.service_user_id) en lugar de sudo.
        inbox = Inbox.create({
            "idempotency_key": idem_key,
            "request_id": request_id,
            "key_id": key_id,
            "event_type": event_type,
            "body_hash": body_hash,
            "payload": raw.decode("utf-8"),
        })
        try:
            with request.env.cr.savepoint():
                data = handler(self._service_env(), payload, inbox)
            status, body = 200, errors.ok_body(request_id, idem_key, data)
            inbox.write({"state": "done", "applied": bool((data or {}).get("applied"))})
        except errors.WalvyError as exc:
            status = exc.http_status
            body = errors.error_body(request_id, idem_key, exc.code, exc.message,
                                     exc.field, exc.retryable, exc.details)
            if status >= 500 or exc.retryable:
                # no guardar como resultado final: Walvy reintentará con la misma clave
                inbox.unlink()
                return reply(status, body)
            inbox.write({"state": "error"})
        inbox.write({"http_status": status, "response_body": json.dumps(body, ensure_ascii=False)})
        return reply(status, body)

    @staticmethod
    def _service_env():
        user_id = request.env["ir.config_parameter"].sudo().get_int("walvy.service_user_id")
        if user_id:
            return request.env(user=user_id)
        return request.env(su=True)
