"""Utilidades compartidas por los tests de todos los paquetes."""
from unittest.mock import patch

from odoo.tests.common import TransactionCase

from ..services import http_client

TEST_KEY_ID = "walvy-to-odoo-test-01"
TEST_SECRET = "clave-de-prueba-NO-usar-en-produccion"


def fake_result(http_status=200, json_body=None, retry_after=None, error=None):
    """Resultado de transporte simulado para walvy.outbox._record_result."""
    import json
    return http_client.TransportResult(
        http_status=http_status,
        body_text=json.dumps(json_body) if json_body is not None else "",
        json_body=json_body,
        request_id="00000000-0000-4000-8000-000000000000",
        retry_after=retry_after,
        error=error,
    )


def patch_inbound_keys(keys=None):
    return patch("odoo.addons.walvy_integration.services.secrets.get_inbound_keys",
                 return_value=keys if keys is not None else {TEST_KEY_ID: TEST_SECRET})


class WalvyCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.params = cls.env["ir.config_parameter"].sudo()
        cls.Outbox = cls.env["walvy.outbox"]
