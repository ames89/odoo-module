"""Serializadores explícitos de payloads (contrato secciones 3 y 4).

STUB. Lo llenan los paquetes de Contratación (servicio 1) y Beneficiarios
(servicio 2). Reglas: no exportar recordsets completos, no enviar montos,
RUT personal ni datos B2C; fechas puras 'YYYY-MM-DD' e instantes UTC 'Z';
correos normalizados (minúsculas, sin espacios).
"""


def normalize_email(email):
    return (email or "").strip().lower() or None


def utc_instant(dt):
    """datetime naive UTC (como los guarda Odoo) -> '2026-12-05T14:30:00Z'."""
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def contract_event_payload(contract, event_type, contract_version):
    """Paquete 1: dict del evento de contratación (3.2/3.4)."""
    raise NotImplementedError("Servicio 1: pendiente (paquete Contratación)")


def beneficiary_batch_payload(batch):
    """Paquete 2: dict del lote de beneficiarios (4.2/4.4)."""
    raise NotImplementedError("Servicio 2: pendiente (paquete Beneficiarios)")
