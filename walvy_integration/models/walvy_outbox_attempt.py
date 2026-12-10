from odoo import fields, models


class WalvyOutboxAttempt(models.Model):
    """Registro de cada intento (contrato 2.9). Sin secretos ni firmas."""
    _name = "walvy.outbox.attempt"
    _description = "Walvy: intento de envío"
    _order = "id desc"

    outbox_id = fields.Many2one("walvy.outbox", required=True, ondelete="cascade", index=True)
    attempt_no = fields.Integer(required=True)
    sent_at = fields.Datetime(default=fields.Datetime.now, required=True)
    request_id = fields.Char("X-Request-Id")
    key_id = fields.Char("X-Walvy-Key-Id")
    http_status = fields.Integer(help="0 = timeout o sin conexión")
    error_code = fields.Char()
    duration_ms = fields.Integer()
    response_excerpt = fields.Text()
