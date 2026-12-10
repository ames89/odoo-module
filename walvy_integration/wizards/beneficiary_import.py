"""PAQUETE 2 (Beneficiarios) - importación de nómina CSV/Excel.

Valida antes de confirmar (formato de correo, duplicados, cupo). Importar
no es sincronizar: crea beneficiarios en borrador; el envío lo hace el lote.
"""
from odoo import fields, models


class WalvyBeneficiaryImport(models.TransientModel):
    _name = "walvy.beneficiary.import"
    _description = "Walvy: importar beneficiarios"

    file = fields.Binary("Archivo", required=True)
    filename = fields.Char()
    partner_id = fields.Many2one("res.partner", "Empresa")

    def action_import(self):
        """PAQUETE 2: leer el archivo, validar y crear walvy.beneficiary."""
        raise NotImplementedError("Importación pendiente (paquete Beneficiarios)")
