"""Handlers de avisos entrantes Walvy -> Odoo (servicio 3, sección 5).

Interfaz para el paquete de Avisos: cada handler recibe
    (env, payload: dict, inbox: walvy.inbox record)
y devuelve un dict con el 'data' de la respuesta (debe incluir 'applied').
Para rechazar, lanza services.errors.WalvyError(code, message, http_status).

El controller ya autenticó la solicitud y registró el nonce antes de
llamar al handler. env viene con el usuario de servicio configurado.
"""
from .errors import WalvyError, NOT_IMPLEMENTED

EVENT_TYPES = (
    "beneficiary.activated",
    "beneficiary.invitation_expired",
    "contract.access_suspended",
    "contract.access_restored",
)


def _not_implemented(env, payload, inbox):
    raise WalvyError(NOT_IMPLEMENTED, "Aviso aún no implementado en Odoo", http_status=501)


# Los paquetes reemplazan cada entrada con su función real.
HANDLERS = {event_type: _not_implemented for event_type in EVENT_TYPES}
