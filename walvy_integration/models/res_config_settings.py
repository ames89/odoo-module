"""Ajustes de la integración. Ninguna clave secreta pasa por aquí: las
claves se leen de entorno/odoo.conf (services/secrets.py); la vista solo
muestra si están configuradas."""
from odoo import api, fields, models

from ..services import secrets


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    walvy_base_url = fields.Char(
        "URL base Walvy", config_parameter="walvy.base_url",
        help="p.ej. https://api-dev.walvy.cl (sin barra final)")
    walvy_path_contracts = fields.Char(
        "Ruta servicio 1", config_parameter="walvy.path_contracts",
        default="/integrations/odoo/v1/contracts/events")
    walvy_path_batches = fields.Char(
        "Ruta servicio 2", config_parameter="walvy.path_batches",
        default="/integrations/odoo/v1/beneficiaries/batches")
    walvy_timeout = fields.Integer(
        "Tiempo máximo por llamada (s)", config_parameter="walvy.timeout", default=30)
    walvy_max_attempts = fields.Integer(
        "Intentos totales", config_parameter="walvy.max_attempts", default=6)
    walvy_backoff = fields.Char(
        "Espera entre intentos (s)", config_parameter="walvy.backoff",
        default="60,300,900,3600,14400")
    walvy_batch_size = fields.Integer(
        "Máximo de operaciones por lote", config_parameter="walvy.batch_size", default=100)
    walvy_dispatch_enabled = fields.Boolean(
        "Envío a Walvy activo", config_parameter="walvy.dispatch_enabled")
    walvy_inbound_enabled = fields.Boolean(
        "Recepción de avisos activa", config_parameter="walvy.inbound_enabled")
    walvy_timestamp_window = fields.Integer(
        "Ventana de timestamp (s)", config_parameter="walvy.timestamp_window", default=300)
    walvy_nonce_ttl = fields.Integer(
        "Retención anti-replay (s)", config_parameter="walvy.nonce_ttl", default=600)
    walvy_retention_days = fields.Integer(
        "Retención de idempotencia (días)", config_parameter="walvy.retention_days", default=90)
    walvy_max_body_bytes = fields.Integer(
        "Tamaño máximo de aviso (bytes)", config_parameter="walvy.max_body_bytes",
        default=1048576)
    walvy_service_user_id = fields.Many2one(
        "res.users", "Usuario de servicio",
        config_parameter="walvy.service_user_id",
        help="Usuario con el que se aplican los avisos entrantes. No usar admin.")

    walvy_out_key_status = fields.Char("Clave saliente", compute="_compute_walvy_key_status")
    walvy_in_key_status = fields.Char("Claves entrantes", compute="_compute_walvy_key_status")

    @api.depends("walvy_base_url")
    def _compute_walvy_key_status(self):
        key_id, secret = secrets.get_outbound_key()
        out_status = ("Configurada (%s)" % key_id) if key_id and secret else "No configurada"
        in_keys = secrets.get_inbound_keys()
        in_status = ("Configuradas: %s" % ", ".join(sorted(in_keys))) if in_keys else "No configuradas"
        for rec in self:
            rec.walvy_out_key_status = out_status
            rec.walvy_in_key_status = in_status
