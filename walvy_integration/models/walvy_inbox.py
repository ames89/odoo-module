"""Bandeja de entrada Walvy -> Odoo (servicio 3): idempotencia por
Idempotency-Key, guardando la respuesta al menos 30 días (contrato 2.7)."""
from datetime import timedelta

from odoo import api, fields, models


class WalvyInbox(models.Model):
    _name = "walvy.inbox"
    _description = "Walvy: aviso entrante"
    _order = "id desc"
    _rec_name = "idempotency_key"

    idempotency_key = fields.Char(required=True, readonly=True, index=True)
    request_id = fields.Char("X-Request-Id (primer intento)", readonly=True)
    key_id = fields.Char("X-Walvy-Key-Id", readonly=True)
    event_type = fields.Char(readonly=True, index=True)
    occurred_at = fields.Datetime(readonly=True)
    body_hash = fields.Char("SHA-256 cuerpo", readonly=True)
    payload = fields.Text(readonly=True)
    state = fields.Selection(
        [("processing", "Procesando"), ("done", "Procesado"), ("error", "Error")],
        default="processing", required=True, readonly=True, index=True)
    http_status = fields.Integer(readonly=True)
    response_body = fields.Text(readonly=True, help="Respuesta original, para replayed: true")
    applied = fields.Boolean(readonly=True)

    _idempotency_key_uniq = models.Constraint(
        "UNIQUE(idempotency_key)", "La Idempotency-Key entrante debe ser única.")

    @api.model
    def _gc_old_entries(self):
        days = max(self.env["ir.config_parameter"].sudo().get_int("walvy.retention_days", 90), 30)
        limit = fields.Datetime.now() - timedelta(days=days)
        self.search([("state", "!=", "processing"), ("create_date", "<", limit)]).unlink()
