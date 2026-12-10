"""Códigos de error estables del contrato y forma estándar de respuesta (2.5)."""

# Autenticación (401)
UNKNOWN_KEY = "UNKNOWN_KEY"
TIMESTAMP_OUT_OF_RANGE = "TIMESTAMP_OUT_OF_RANGE"
INVALID_SIGNATURE = "INVALID_SIGNATURE"
REPLAYED_REQUEST = "REPLAYED_REQUEST"

# Servicio 3 en Odoo (5.5)
UNKNOWN_EVENT_TYPE = "UNKNOWN_EVENT_TYPE"
CONTRACT_NOT_FOUND = "CONTRACT_NOT_FOUND"
BENEFICIARY_NOT_FOUND = "BENEFICIARY_NOT_FOUND"
ID_MISMATCH = "ID_MISMATCH"
BENEFICIARY_REMOVED = "BENEFICIARY_REMOVED"

# Idempotencia (2.7)
IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
REQUEST_IN_PROGRESS = "REQUEST_IN_PROGRESS"

# Propios del scaffold
INVALID_REQUEST = "INVALID_REQUEST"
PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
NOT_CONFIGURED = "NOT_CONFIGURED"
NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


class WalvyError(Exception):
    """Error de negocio que un handler entrante puede lanzar para responder
    con el formato estándar."""

    def __init__(self, code, message="", http_status=400, field=None,
                 retryable=False, details=None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.http_status = http_status
        self.field = field
        self.retryable = retryable
        self.details = details or {}


def ok_body(request_id, idempotency_key, data, replayed=False):
    return {
        "status": "ok",
        "request_id": request_id,
        "idempotency_key": idempotency_key,
        "replayed": replayed,
        "data": data or {},
    }


def error_body(request_id, idempotency_key, code, message="", field=None,
               retryable=False, details=None):
    return {
        "status": "error",
        "request_id": request_id,
        "idempotency_key": idempotency_key,
        "error": {
            "code": code,
            "message": message or code,
            "field": field,
            "retryable": retryable,
            "details": details or {},
        },
    }
