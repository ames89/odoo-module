import json
import time
import uuid

from odoo.tests import HttpCase, tagged

from ..services import hmac_signer
from .common import TEST_KEY_ID, TEST_SECRET, patch_inbound_keys

ROUTE = "/walvy/v1/events"


@tagged("post_install", "-at_install", "walvy")
class TestEventsController(HttpCase):

    def setUp(self):
        super().setUp()
        self.env["ir.config_parameter"].sudo().set_bool("walvy.inbound_enabled", True)

    def _post(self, payload, key_id=TEST_KEY_ID, secret=TEST_SECRET, tamper=False,
              request_id=None, idem=None):
        body = hmac_signer.serialize_payload(payload)
        headers = hmac_signer.build_signed_headers(
            key_id, secret, "POST", ROUTE, body, idem or str(uuid.uuid4()),
            timestamp=int(time.time()), request_id=request_id)
        if tamper:
            body += b" "
        return self.url_open(ROUTE, data=body, headers=headers), headers

    def test_disabled_returns_503(self):
        self.env["ir.config_parameter"].sudo().set_bool("walvy.inbound_enabled", False)
        with patch_inbound_keys():
            res, _h = self._post({"event_type": "beneficiary.activated"})
        self.assertEqual(res.status_code, 503)

    def test_invalid_signature(self):
        with patch_inbound_keys():
            res, _h = self._post({"event_type": "beneficiary.activated"}, tamper=True)
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["error"]["code"], "INVALID_SIGNATURE")

    def test_unknown_key(self):
        with patch_inbound_keys():
            res, _h = self._post({"event_type": "beneficiary.activated"}, key_id="otra")
        self.assertEqual(res.json()["error"]["code"], "UNKNOWN_KEY")

    def test_replay(self):
        rid = str(uuid.uuid4())
        with patch_inbound_keys():
            self._post({"event_type": "beneficiary.activated"}, request_id=rid)
            res, _h = self._post({"event_type": "beneficiary.activated"}, request_id=rid)
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["error"]["code"], "REPLAYED_REQUEST")

    def test_unknown_event_type(self):
        with patch_inbound_keys():
            res, _h = self._post({"event_type": "otra.cosa"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "UNKNOWN_EVENT_TYPE")

    def test_stub_handler_fails_closed(self):
        with patch_inbound_keys():
            res, _h = self._post({"event_type": "beneficiary.activated"})
        self.assertEqual(res.status_code, 501)
        self.assertFalse(self.env["walvy.inbox"].sudo().search_count([]))

    def test_idempotent_replay_and_conflict(self):
        from unittest.mock import patch
        from ..services import event_handlers

        def fake_handler(env, payload, inbox):
            return {"event_type": payload["event_type"], "applied": True}

        idem = str(uuid.uuid4())
        with patch_inbound_keys(), patch.dict(event_handlers.HANDLERS,
                                              {"beneficiary.activated": fake_handler}):
            first, _h = self._post({"event_type": "beneficiary.activated"}, idem=idem)
            again, _h = self._post({"event_type": "beneficiary.activated"}, idem=idem)
            other, _h = self._post({"event_type": "beneficiary.activated", "x": 1}, idem=idem)
        self.assertEqual(first.status_code, 200)
        self.assertFalse(first.json()["replayed"])
        self.assertEqual(again.status_code, 200)
        self.assertTrue(again.json()["replayed"])
        self.assertEqual(other.status_code, 409)
        self.assertEqual(other.json()["error"]["code"], "IDEMPOTENCY_CONFLICT")
