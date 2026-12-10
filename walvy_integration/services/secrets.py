"""Resolución de claves HMAC. Las claves NUNCA viven en la base de datos
ni en el código (contrato 2.2): se leen del entorno o de odoo.conf.

Prioridad: variable de entorno > opción en odoo.conf.

    Odoo -> Walvy (firma saliente):
        WALVY_OUT_KEY_ID   / walvy_out_key_id    p.ej. odoo-to-walvy-dev-01
        WALVY_OUT_SECRET   / walvy_out_secret
    Walvy -> Odoo (verificación entrante, admite varias para rotación):
        WALVY_IN_KEYS      / walvy_in_keys       "id1:secreto1,id2:secreto2"
"""
import os


def _option(name):
    value = os.environ.get(name.upper())
    if value:
        return value.strip()
    try:
        from odoo.tools import config
    except ImportError:  # uso fuera de Odoo (tests puros)
        return None
    value = config.get(name)
    return value.strip() if isinstance(value, str) and value.strip() else None


def get_outbound_key():
    """:returns: (key_id, secret) o (None, None) si no está configurada."""
    return _option("walvy_out_key_id"), _option("walvy_out_secret")


def parse_keys(raw):
    keys = {}
    for chunk in (raw or "").split(","):
        chunk = chunk.strip()
        if not chunk or ":" not in chunk:
            continue
        key_id, secret = chunk.split(":", 1)
        if key_id.strip() and secret.strip():
            keys[key_id.strip()] = secret.strip()
    return keys


def get_inbound_keys():
    """:returns: dict {key_id: secret}; vacío si no hay claves configuradas."""
    return parse_keys(_option("walvy_in_keys"))
