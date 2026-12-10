"""Walvy simulado para tests (contrato sección 6, punto 1).

STUB: los paquetes 1 y 2 agregan respuestas para los 26 casos mínimos.
Uso típico: parchear services.http_client.post_signed con MockWalvy().post.
"""
from .common import fake_result


class MockWalvy:

    def __init__(self):
        self.calls = []
        self.responses = []  # cola de (http_status, json_body) a devolver

    def queue(self, http_status, json_body=None):
        self.responses.append((http_status, json_body))

    def post(self, base_url, path, body, idempotency_key, key_id, secret, timeout=30):
        self.calls.append({"path": path, "body": body, "idempotency_key": idempotency_key})
        if not self.responses:
            return fake_result(None, error="Timeout")
        status, json_body = self.responses.pop(0)
        return fake_result(status, json_body)
