{
    "name": "Walvy Integration",
    "summary": "Integración Odoo <-> Backend Walvy: contratación, beneficiarios y avisos (HMAC v1)",
    "description": """
Conector entre Odoo y el backend de Walvy según el contrato de los tres
servicios (borrador 08/12/2026):

1. Contratación (Odoo -> Walvy)
2. Beneficiarios por lotes (Odoo -> Walvy)
3. Activaciones y avisos (Walvy -> Odoo, POST /walvy/v1/events)

Este es el paquete 0 (scaffold): cola de salida (outbox), bandeja de
entrada (inbox) con anti-replay, firma HMAC v1, configuración, cron de
reintentos y endpoint receptor que falla cerrado. La lógica de negocio de
cada servicio se agrega en paquetes posteriores. Ver README.md.
""",
    "version": "20.0.0.1.0",
    "category": "Technical",
    "author": "Walvy",
    "license": "LGPL-3",
    # Solo 'base' a propósito: agregar sale_management / account / suscripciones
    # únicamente cuando el inventario confirme el nombre técnico real (guía, paso 3).
    "depends": ["base"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/walvy_security.xml",
        "security/ir.access.csv",
        "data/ir_config_parameter.xml",
        "data/ir_cron.xml",
        "views/walvy_outbox_views.xml",
        "views/walvy_inbox_views.xml",
        "views/walvy_beneficiary_views.xml",
        "views/walvy_beneficiary_batch_views.xml",
        "views/beneficiary_import_views.xml",
        "views/res_config_settings_views.xml",
        "views/walvy_menus.xml",
    ],
    "installable": True,
    "application": False,
}
