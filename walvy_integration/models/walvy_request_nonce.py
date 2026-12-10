"""Anti-replay de X-Request-Id (contrato 2.2 paso 4): persistente y
compartido entre workers gracias a la restricción UNIQUE."""
from datetime import timedelta

from odoo import api, fields, models


class WalvyRequestNonce(models.Model):
    _name = "walvy.request.nonce"
    _description = "Walvy: X-Request-Id visto (anti-replay)"
    _order = "id desc"
    _log_access = False

    request_id = fields.Char(required=True, index=True)
    key_id = fields.Char()
    seen_at = fields.Datetime(required=True, default=fields.Datetime.now)

    _request_id_uniq = models.Constraint(
        "UNIQUE(request_id)", "X-Request-Id ya visto.")

    @api.model
    def _register_request_id(self, request_id, key_id):
        """Registra el nonce. :returns: False si ya se había visto (replay)."""
        self.env.cr.execute(
            "INSERT INTO walvy_request_nonce (request_id, key_id, seen_at) "
            "VALUES (%s, %s, now() at time zone 'UTC') "
            "ON CONFLICT (request_id) DO NOTHING RETURNING id", (request_id, key_id))
        return bool(self.env.cr.fetchone())

    @api.model
    def _gc_expired(self):
        ttl = self.env["ir.config_parameter"].sudo().get_int("walvy.nonce_ttl", 600)
        limit = fields.Datetime.now() - timedelta(seconds=max(ttl, 600))
        self.env.cr.execute("DELETE FROM walvy_request_nonce WHERE seen_at < %s", (limit,))
