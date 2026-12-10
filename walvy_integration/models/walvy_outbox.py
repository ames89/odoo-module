"""Cola de salida Odoo -> Walvy (patrón outbox transaccional, guía paso 6).

El evento se crea en la MISMA transacción que el cambio comercial
(_enqueue). El cron lo envía después del commit; nunca se hace I/O de red
dentro de create/write.
"""
import hashlib
import json
import logging
import uuid
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services import hmac_signer, http_client, retry_policy, secrets

_logger = logging.getLogger(__name__)

PARAM = "walvy.%s"


class WalvyOutbox(models.Model):
    _name = "walvy.outbox"
    _description = "Walvy: evento saliente"
    _order = "id desc"
    _rec_name = "event_uuid"

    event_uuid = fields.Char(
        "Idempotency-Key", required=True, readonly=True, index=True, copy=False,
        default=lambda self: str(uuid.uuid4()),
        help="UUID del evento o lote. Se repite en todos los reintentos.")
    service = fields.Selection(
        [("contract", "Contratación"), ("beneficiary_batch", "Lote de beneficiarios")],
        required=True, readonly=True)
    event_type = fields.Char(readonly=True, help="p.ej. contract.created o beneficiaries.batch")
    res_model = fields.Char("Modelo origen", readonly=True, index=True)
    res_id = fields.Many2oneReference("ID origen", model_field="res_model", readonly=True)
    # Clave de serialización: un contrato procesa sus eventos/lotes de a uno (2.8).
    # Integer + modelo hasta que el inventario confirme el modelo de contrato real;
    # el paquete de Contratación puede cambiarlo a Many2one.
    contract_model = fields.Char(readonly=True)
    contract_id = fields.Integer("ID contrato Odoo", readonly=True, index=True)
    contract_version = fields.Integer(readonly=True)
    payload = fields.Text(
        readonly=True, required=True,
        help="Bytes JSON exactos (UTF-8) que se firman y se envían. Inmutable.")
    payload_hash = fields.Char("SHA-256 payload", readonly=True)
    state = fields.Selection(
        [("pending", "Pendiente"), ("sending", "Enviando"), ("retry", "Reintento"),
         ("done", "Procesado"), ("failed", "Error"), ("cancelled", "Cancelado")],
        default="pending", required=True, index=True, readonly=True)
    attempt_count = fields.Integer(readonly=True)
    next_attempt_at = fields.Datetime(default=fields.Datetime.now, index=True, readonly=True)
    lease_until = fields.Datetime(readonly=True)
    last_http_status = fields.Integer(readonly=True)
    last_error_code = fields.Char(readonly=True)
    last_error_message = fields.Text(readonly=True)
    response_body = fields.Text(readonly=True, help="Última respuesta (saneada)")
    attempt_ids = fields.One2many("walvy.outbox.attempt", "outbox_id", "Intentos", readonly=True)

    _event_uuid_uniq = models.Constraint(
        "UNIQUE(event_uuid)", "La Idempotency-Key del evento debe ser única.")

    # ------------------------------------------------------------------
    # API pública para los paquetes
    # ------------------------------------------------------------------
    @api.model
    def _enqueue(self, service, event_type, record, payload_dict, contract=None,
                 contract_version=None, event_uuid=None):
        """Crea un evento saliente. Llamar dentro de la transacción de negocio.

        :param service: 'contract' | 'beneficiary_batch'
        :param record: recordset origen (contrato, lote...) o None
        :param payload_dict: dict ya serializable (de services.serializers)
        :param contract: recordset del contrato, para serializar por contrato
        :param event_uuid: forzar Idempotency-Key (p.ej. batch_id del lote)
        :returns: walvy.outbox record
        """
        body = hmac_signer.serialize_payload(payload_dict)
        vals = {
            "service": service,
            "event_type": event_type,
            "payload": body.decode("utf-8"),
            "payload_hash": hashlib.sha256(body).hexdigest(),
            "contract_version": contract_version or 0,
        }
        if event_uuid:
            vals["event_uuid"] = event_uuid
        if record:
            record.ensure_one()
            vals.update(res_model=record._name, res_id=record.id)
        if contract:
            contract.ensure_one()
            vals.update(contract_model=contract._name, contract_id=contract.id)
        return self.sudo().create(vals)

    def action_retry_now(self):
        """Reenvío manual con la MISMA Idempotency-Key (contrato 2.9)."""
        for rec in self:
            if rec.state not in ("failed", "retry", "pending"):
                raise UserError(_("Solo se reenvían eventos pendientes o en error."))
        self.write({"state": "retry", "next_attempt_at": fields.Datetime.now(),
                    "lease_until": False})
        return True

    def action_cancel(self):
        self.filtered(lambda r: r.state != "done").write({"state": "cancelled"})
        return True

    # ------------------------------------------------------------------
    # Configuración
    # ------------------------------------------------------------------
    # Odoo 20: ir.config_parameter usa getters tipados (get_str/get_int/get_bool).
    def _param_str(self, key, default=""):
        return self.env["ir.config_parameter"].sudo().get_str(PARAM % key, default)

    def _param_int(self, key, default=0):
        return self.env["ir.config_parameter"].sudo().get_int(PARAM % key, default)

    def _param_bool(self, key, default=False):
        return self.env["ir.config_parameter"].sudo().get_bool(PARAM % key, default)

    def _service_path(self):
        self.ensure_one()
        if self.service == "contract":
            return self._param_str("path_contracts", "/integrations/odoo/v1/contracts/events")
        return self._param_str("path_batches", "/integrations/odoo/v1/beneficiaries/batches")

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_dispatch(self, limit=20):
        """Envía eventos listos. Lotes breves; sin bucles ilimitados ni sleep.

        STUB funcional: transporte, reintentos y registro de intentos están
        implementados; la aplicación de la respuesta al negocio se delega en
        _walvy_on_outbox_result() del modelo origen (paquetes 1 y 2).
        """
        if not self._param_bool("dispatch_enabled"):
            _logger.info("Walvy: envío desactivado (walvy.dispatch_enabled).")
            return
        base_url = self._param_str("base_url")
        key_id, secret = secrets.get_outbound_key()
        if not base_url or not key_id or not secret:
            _logger.warning("Walvy: falta base_url o clave saliente; no se envía nada.")
            return
        now = fields.Datetime.now()
        candidates = self.search([
            ("state", "in", ("pending", "retry", "sending")),
            ("next_attempt_at", "<=", now),
            "|", ("lease_until", "=", False), ("lease_until", "<", now),
        ], order="next_attempt_at, id", limit=limit * 3)
        records = candidates._select_one_per_contract()[:limit]
        for rec in records:
            if not rec._claim():
                continue
            rec._send_one(base_url, key_id, secret)
            cron = self.env["ir.cron"]
            if hasattr(cron, "_commit_progress"):
                cron._commit_progress(1)
            else:  # pragma: no cover - versiones sin _commit_progress
                self.env.cr.commit()

    def _select_one_per_contract(self):
        """Solo el evento más antiguo pendiente de cada contrato (orden 2.8)."""
        selected = self.browse()
        busy = set()
        for rec in self:
            key = (rec.contract_model, rec.contract_id) if rec.contract_id else ("id", rec.id)
            if key in busy:
                continue
            older = rec.contract_id and self.search_count([
                ("contract_model", "=", rec.contract_model),
                ("contract_id", "=", rec.contract_id),
                ("state", "in", ("pending", "retry", "sending")),
                ("id", "<", rec.id),
            ])
            busy.add(key)
            if not older:
                selected |= rec
        return selected

    def _claim(self):
        """Reclama el registro con lease y lo confirma ANTES del I/O."""
        self.ensure_one()
        lease = fields.Datetime.now() + timedelta(
            seconds=self._param_int("timeout", 30) + 60)
        self.env.cr.execute(
            """UPDATE walvy_outbox SET state = 'sending', lease_until = %s
                WHERE id = %s AND (lease_until IS NULL OR lease_until < now() at time zone 'UTC')
                  AND state IN ('pending', 'retry', 'sending')
            RETURNING id""", (lease, self.id))
        claimed = bool(self.env.cr.fetchone())
        self.env.cr.commit()
        self.invalidate_recordset()
        return claimed

    def _send_one(self, base_url, key_id, secret):
        self.ensure_one()
        timeout = self._param_int("timeout", 30)
        result = http_client.post_signed(
            base_url, self._service_path(), self.payload.encode("utf-8"),
            self.event_uuid, key_id, secret, timeout=timeout)
        self._record_result(result, key_id)

    def _record_result(self, result, key_id):
        self.ensure_one()
        error = (result.json or {}).get("error") or {}
        outcome = retry_policy.classify(result.http_status, error.get("code"), error.get("retryable"))
        attempt_no = self.attempt_count + 1
        self.env["walvy.outbox.attempt"].sudo().create({
            "outbox_id": self.id,
            "attempt_no": attempt_no,
            "request_id": result.request_id,
            "key_id": key_id,
            "http_status": result.http_status or 0,
            "error_code": error.get("code") or result.error,
            "duration_ms": result.duration_ms,
            "response_excerpt": (result.body_text or "")[:2000],
        })
        vals = {
            "attempt_count": attempt_no,
            "last_http_status": result.http_status or 0,
            "last_error_code": error.get("code") or result.error or False,
            "last_error_message": error.get("message") or False,
            "response_body": result.body_text or False,
            "lease_until": False,
        }
        if outcome == retry_policy.RETRY:
            delay = retry_policy.next_delay(
                attempt_no,
                retry_policy.parse_backoff(self._param_str("backoff", "60,300,900,3600,14400")),
                self._param_int("max_attempts", 6),
                result.retry_after,
            )
            if delay is None:
                vals["state"] = "failed"
            else:
                vals.update(state="retry",
                            next_attempt_at=fields.Datetime.now() + timedelta(seconds=delay))
        else:
            vals["state"] = "done" if outcome == retry_policy.DONE else "failed"
        self.write(vals)
        if vals["state"] in ("done", "failed"):
            self._apply_result_to_source(result)

    def _apply_result_to_source(self, result):
        """Hook para los paquetes: el modelo origen implementa
        _walvy_on_outbox_result(outbox, http_status, response_json)."""
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return
        source = self.env[self.res_model].browse(self.res_id).exists()
        handler = getattr(source, "_walvy_on_outbox_result", None)
        if source and handler:
            handler(self, result.http_status, result.json)

    @api.model
    def _gc_old_events(self):
        """Borra eventos terminados más antiguos que la retención (>= 30 días)."""
        days = max(self._param_int("retention_days", 90), 30)
        limit = fields.Datetime.now() - timedelta(days=days)
        self.search([("state", "in", ("done", "cancelled")), ("create_date", "<", limit)]).unlink()

    def payload_as_dict(self):
        self.ensure_one()
        return json.loads(self.payload)
