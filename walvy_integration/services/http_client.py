"""Cliente HTTP saliente Odoo -> Walvy. Solo transporte: firma y envía los
bytes exactos del outbox; no interpreta reglas de negocio."""
import logging
import time

import requests

from . import hmac_signer

_logger = logging.getLogger(__name__)


class TransportResult:
    __slots__ = ("http_status", "body_text", "json", "request_id", "duration_ms",
                 "retry_after", "error")

    def __init__(self, http_status=None, body_text="", json_body=None, request_id=None,
                 duration_ms=0, retry_after=None, error=None):
        self.http_status = http_status
        self.body_text = body_text
        self.json = json_body
        self.request_id = request_id
        self.duration_ms = duration_ms
        self.retry_after = retry_after
        self.error = error


def post_signed(base_url, path, body, idempotency_key, key_id, secret, timeout=30):
    """POST firmado. Nunca lanza por errores de red: los devuelve en el resultado.

    :param body: bytes exactos (los del outbox), no un dict
    """
    headers = hmac_signer.build_signed_headers(key_id, secret, "POST", path, body, idempotency_key)
    request_id = headers[hmac_signer.HEADER_REQUEST_ID]
    url = base_url.rstrip("/") + path
    started = time.monotonic()
    try:
        response = requests.post(
            url, data=body, headers=headers,
            timeout=(5, max(int(timeout) - 5, 1)),
            verify=True, allow_redirects=False,
        )
    except requests.RequestException as exc:
        _logger.warning("Walvy POST %s falló sin respuesta: %s", path, type(exc).__name__)
        return TransportResult(request_id=request_id, error=type(exc).__name__,
                               duration_ms=int((time.monotonic() - started) * 1000))
    try:
        json_body = response.json()
    except ValueError:
        json_body = None
    return TransportResult(
        http_status=response.status_code,
        body_text=response.text[:20000],
        json_body=json_body,
        request_id=request_id,
        duration_ms=int((time.monotonic() - started) * 1000),
        retry_after=response.headers.get("Retry-After"),
    )
