"""Clasificación de respuestas y espera entre intentos (contrato 2.6 y 2.9).
Python puro."""

DEFAULT_BACKOFF = (60, 300, 900, 3600, 14400)  # 1 min, 5 min, 15 min, 1 h, 4 h
DEFAULT_MAX_ATTEMPTS = 6

# Resultado de clasificar un intento
DONE = "done"          # 200/201: procesado (o replayed)
RETRY = "retry"        # falla temporal: se reprograma
FAILED = "failed"      # error definitivo: revisión manual, no se reintenta


def parse_backoff(raw):
    try:
        values = tuple(int(v) for v in str(raw).split(",") if v.strip())
    except ValueError:
        return DEFAULT_BACKOFF
    return values or DEFAULT_BACKOFF


def classify(http_status, error_code=None, retryable=None):
    """Decide qué hacer tras un intento.

    :param http_status: int, o None si hubo timeout / sin conexión
    :param error_code: error.code del cuerpo, si vino
    :param retryable: error.retryable del cuerpo, si vino
    """
    if http_status is None:
        return RETRY
    if http_status in (200, 201):
        return DONE
    if http_status == 429 or http_status >= 500:
        return RETRY
    # 409 REQUEST_IN_PROGRESS es la excepción explícita reintentable (2.7)
    if http_status == 409 and (error_code == "REQUEST_IN_PROGRESS" or retryable is True):
        return RETRY
    return FAILED


def next_delay(attempt_count, backoff=DEFAULT_BACKOFF, max_attempts=DEFAULT_MAX_ATTEMPTS,
               retry_after=None):
    """Segundos hasta el próximo intento, o None si ya se agotaron.

    :param attempt_count: intentos ya realizados (>= 1)
    :param retry_after: valor de Retry-After (segundos) de un 429, si vino
    """
    if attempt_count >= max_attempts:
        return None
    idx = min(max(attempt_count - 1, 0), len(backoff) - 1)
    delay = backoff[idx]
    if retry_after:
        try:
            delay = max(delay, int(retry_after))
        except (TypeError, ValueError):
            pass
    return delay
