"""PAQUETE 1 (Contratación) - empresa cliente.

Contrato 3.2: company.odoo_company_id, rut, legal_name, contact_email;
Walvy devuelve walvy_company_id. Validar RUT con dígito verificador
(400 INVALID_COMPANY_RUT). Comprobar la localización chilena instalada
antes de reutilizar 'vat'.
"""
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    walvy_company_id = fields.Char("ID empresa Walvy", copy=False, readonly=True, index=True)
