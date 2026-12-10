"""Firma HMAC-SHA256 v1 del contrato Odoo <-> Walvy (sección 2.2).

Python puro, sin dependencias de Odoo, para poder probarlo aislado.

Cadena a firmar (6 líneas separadas por "\\n"):
    v1
    <X-Walvy-Timestamp>
    <X-Request-Id>
    <MÉTODO en mayúsculas>
    <ruta sin dominio ni query>
    <sha256 hex minúscula del cuerpo exacto>

Firma: "v1=" + hex(HMAC-SHA256(secreto, cadena)).

Nota (guía p. 11): Idempotency-Key NO entra en la firma v1. No cambiar el
esquema unilateralmente; si se acuerda una v2 se agrega aquí con su prefijo.
"""
import hashlib
import hmac
import json
import time
import uuid

SCHEME = "v1"
SIGNATURE_PREFIX = "v1="

HEADER_KEY_ID = "X-Walvy-Key-Id"
HEADER_TIMESTAMP = "X-Walvy-Timestamp"
HEADER_REQUEST_ID = "X-Request-Id"
HEADER_SIGNATURE = "X-Walvy-Signature"
HEADER_IDEMPOTENCY_KEY = "Idempotency-Key"
CONTENT_TYPE = "application/json; charset=utf-8"


class SignatureError(Exception):
    """Error de autenticación con el código estable del contrato (401)."""

    def __init__(self, code, message=""):
        super().__init__(message or code)
        self.code = code


def serialize_payload(payload):
    """Serializa una sola vez a los bytes exactos que se firman y se envían.

    Guardar estos bytes en el outbox y no volver a serializar en reintentos.
    """
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def body_sha256(body):
    return hashlib.sha256(body).hexdigest()


def canonical_string(timestamp, request_id, method, path, body):
    return "\n".join([
        SCHEME,
        str(int(timestamp)),
        str(request_id),
        method.upper(),
        path,
        body_sha256(body),
    ])


def compute_signature(secret, timestamp, request_id, method, path, body):
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    canonical = canonical_string(timestamp, request_id, method, path, body)
    digest = hmac.new(secret, canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return SIGNATURE_PREFIX + digest


def build_signed_headers(key_id, secret, method, path, body, idempotency_key,
                         timestamp=None, request_id=None):
    """Encabezados de una solicitud saliente. Cada intento: timestamp,
    X-Request-Id y firma nuevos; Idempotency-Key se conserva."""
    timestamp = int(timestamp if timestamp is not None else time.time())
    request_id = request_id or str(uuid.uuid4())
    return {
        "Content-Type": CONTENT_TYPE,
        HEADER_KEY_ID: key_id,
        HEADER_TIMESTAMP: str(timestamp),
        HEADER_REQUEST_ID: request_id,
        HEADER_SIGNATURE: compute_signature(secret, timestamp, request_id, method, path, body),
        HEADER_IDEMPOTENCY_KEY: str(idempotency_key),
    }


def verify_request(headers, method, path, body, keys, window_seconds=300, now=None):
    """Valida pasos 1-3 de la sección 2.2 (clave, reloj, firma).

    El paso 4 (anti-replay de X-Request-Id) necesita estado persistente y lo
    hace el llamador con walvy.request.nonce.

    :param headers: mapping de encabezados (case-insensitive si viene de werkzeug)
    :param keys: dict {key_id: secreto} vigentes para esta dirección
    :returns: (key_id, request_id, timestamp)
    :raises SignatureError: con UNKNOWN_KEY, TIMESTAMP_OUT_OF_RANGE o INVALID_SIGNATURE
    """
    key_id = headers.get(HEADER_KEY_ID)
    timestamp = headers.get(HEADER_TIMESTAMP)
    request_id = headers.get(HEADER_REQUEST_ID)
    signature = headers.get(HEADER_SIGNATURE)

    if not key_id or key_id not in keys:
        raise SignatureError("UNKNOWN_KEY")
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        raise SignatureError("TIMESTAMP_OUT_OF_RANGE")
    now = int(now if now is not None else time.time())
    if abs(now - ts) >= window_seconds:
        raise SignatureError("TIMESTAMP_OUT_OF_RANGE")
    if not request_id or not signature:
        raise SignatureError("INVALID_SIGNATURE")
    expected = compute_signature(keys[key_id], ts, request_id, method, path, body)
    if not hmac.compare_digest(expected.encode("utf-8"), signature.strip().encode("utf-8")):
        raise SignatureError("INVALID_SIGNATURE")
    return key_id, request_id, ts
