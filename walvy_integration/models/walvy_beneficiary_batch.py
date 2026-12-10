"""PAQUETE 2 (Beneficiarios) - lote de operaciones de un contrato (4.2).

batch_id == Idempotency-Key == walvy.outbox.event_uuid. Un lote por
contrato a la vez; máximo walvy.batch_size operaciones.
"""
import uuid

from odoo import api, fields, models


class WalvyBeneficiaryBatch(models.Model):
    _name = "walvy.beneficiary.batch"
    _description = "Walvy: lote de beneficiarios"
    _order = "id desc"
    _rec_name = "batch_id"

    batch_id = fields.Char(required=True, readonly=True, copy=False, index=True,
                           default=lambda self: str(uuid.uuid4()))
    contract_model = fields.Char(readonly=True)
    contract_id = fields.Integer("ID contrato Odoo", readonly=True, index=True)
    outbox_id = fields.Many2one("walvy.outbox", readonly=True, ondelete="restrict")
    state = fields.Selection(
        [("draft", "Borrador"), ("queued", "En cola"), ("done", "Procesado"),
         ("failed", "Error")], default="draft", required=True, readonly=True)
    received = fields.Integer(readonly=True)
    accepted = fields.Integer(readonly=True)
    rejected = fields.Integer(readonly=True)

    _batch_id_uniq = models.Constraint("UNIQUE(batch_id)", "batch_id debe ser único.")

    @api.model
    def _cron_build_batches(self):
        """PAQUETE 2: agrupar operaciones pendientes por contrato y encolarlas."""
        return True

    def _walvy_on_outbox_result(self, outbox, http_status, response_json):
        """PAQUETE 2: aplicar results por operación (4.3) y contract_quota."""
        return True
