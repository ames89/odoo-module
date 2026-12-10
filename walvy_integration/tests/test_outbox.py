import json

from odoo.tests import tagged

from .common import WalvyCase, fake_result


@tagged("post_install", "-at_install", "walvy")
class TestOutbox(WalvyCase):

    def _enqueue(self):
        partner = self.env["res.partner"].create({"name": "Empresa Test"})
        return self.Outbox._enqueue("contract", "contract.created", partner,
                                    {"event_type": "contract.created", "nombre": "Ñuñoa"},
                                    contract=partner, contract_version=1)

    def test_enqueue_exact_bytes(self):
        ev = self._enqueue()
        self.assertEqual(ev.state, "pending")
        self.assertEqual(ev.payload, '{"event_type":"contract.created","nombre":"Ñuñoa"}')
        self.assertTrue(ev.event_uuid)
        self.assertEqual(len(ev.payload_hash), 64)

    def test_retry_then_fail(self):
        self.params.set_int("walvy.max_attempts", 2)
        ev = self._enqueue()
        ev._record_result(fake_result(503), "k1")
        self.assertEqual(ev.state, "retry")
        self.assertEqual(ev.attempt_count, 1)
        ev._record_result(fake_result(None, error="Timeout"), "k1")
        self.assertEqual(ev.state, "failed")
        self.assertEqual(len(ev.attempt_ids), 2)

    def test_definitive_error_no_retry(self):
        ev = self._enqueue()
        body = {"status": "error", "error": {"code": "STALE_VERSION", "retryable": False}}
        ev._record_result(fake_result(409, body), "k1")
        self.assertEqual(ev.state, "failed")
        self.assertEqual(ev.last_error_code, "STALE_VERSION")

    def test_done(self):
        ev = self._enqueue()
        ev._record_result(fake_result(201, {"status": "ok", "data": {}}), "k1")
        self.assertEqual(ev.state, "done")

    def test_manual_retry_keeps_key(self):
        ev = self._enqueue()
        key = ev.event_uuid
        ev._record_result(fake_result(400, {"error": {"code": "INVALID_DATES"}}), "k1")
        ev.action_retry_now()
        self.assertEqual(ev.state, "retry")
        self.assertEqual(ev.event_uuid, key)

    def test_one_per_contract(self):
        first = self._enqueue()
        second = self.Outbox._enqueue("contract", "contract.renewed", None, {"a": 1},
                                      contract=self.env["res.partner"].browse(first.contract_id),
                                      contract_version=2)
        selected = (first | second)._select_one_per_contract()
        self.assertEqual(selected, first)


@tagged("post_install", "-at_install", "walvy")
class TestDispatch(WalvyCase):

    def test_dispatch_with_mock(self):
        from unittest.mock import patch
        from .mock_walvy import MockWalvy
        self.params.set_bool("walvy.dispatch_enabled", True)
        self.params.set_str("walvy.base_url", "https://walvy.invalid")
        partner = self.env["res.partner"].create({"name": "Empresa Test"})
        ev = self.Outbox._enqueue("contract", "contract.created", partner, {"a": 1},
                                  contract=partner, contract_version=1)
        mock = MockWalvy()
        mock.queue(201, {"status": "ok", "data": {"walvy_contract_id": "ctr_1"}})
        base = "odoo.addons.walvy_integration"
        with patch(base + ".services.secrets.get_outbound_key", return_value=("k1", "s")), \
                patch(base + ".services.http_client.post_signed", side_effect=mock.post), \
                patch.object(type(self.Outbox), "_claim", return_value=True), \
                patch.object(type(self.env["ir.cron"]), "_commit_progress", return_value=1, create=True):
            self.Outbox._cron_dispatch()
        self.assertEqual(ev.state, "done")
        self.assertEqual(mock.calls[0]["body"], b'{"a":1}')
        self.assertEqual(mock.calls[0]["idempotency_key"], ev.event_uuid)
