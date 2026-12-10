"""PAQUETE 2 (Beneficiarios) - beneficiario asociado a un contrato.

Campos mínimos del contrato (4.2/4.3). Sin RUT personal. El paquete 2
agrega el vínculo real al contrato (Many2one) cuando se confirme el modelo,
la normalización/validación de correo y la generación de operaciones.
El paquete 3 (Avisos) actualiza beneficiary_status desde Walvy.
"""
from odoo import fields, models


class WalvyBeneficiary(models.Model):
    _name = "walvy.beneficiary"
    _description = "Walvy: beneficiario"
    _order = "id desc"
    _rec_name = "email"

    email = fields.Char(required=True, index=True)
    first_name = fields.Char()
    last_name = fields.Char()
    partner_id = fields.Many2one("res.partner", "Empresa", index=True)
    contract_model = fields.Char(readonly=True)
    contract_id = fields.Integer("ID contrato Odoo", index=True)
    walvy_beneficiary_id = fields.Char("ID beneficiario Walvy", copy=False, readonly=True, index=True)
    beneficiary_status = fields.Selection(
        [("draft", "Borrador"), ("queued", "En cola"), ("invited", "Invitado"),
         ("active", "Activado"), ("invitation_expired", "Invitación vencida"),
         ("suspended", "Suspendido"), ("removed", "Dado de baja"), ("rejected", "Rechazado")],
        default="draft", required=True, index=True)
    activated_at = fields.Datetime(readonly=True)
    last_event_at = fields.Datetime(readonly=True, help="occurred_at del último aviso aplicado (2.8)")
    last_error_code = fields.Char(readonly=True)
    last_error_message = fields.Text(readonly=True)
    active = fields.Boolean(default=True)
