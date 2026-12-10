from odoo.tests import tagged
from odoo.tests.common import BaseCase

from ..services import hmac_signer

# Vector oficial del contrato (sección 6)
SECRET = "clave-de-prueba-NO-usar-en-produccion"
TS = 1764887467
RID = "9b8a7f6e-5d4c-4b3a-8291-807f6e5d4c3b"
PATH = "/walvy/v1/events"
BODY = b'{"event_type":"beneficiary.activated","odoo_beneficiary_id":1501,"walvy_beneficiary_id":"ben_01HZXA3M5R"}'
SHA = "d8752b1014af636921f1bdfb9400c1712bda71a1a585705582a392e66ef3afdb"
SIG = "v1=dc7c2e265e69dfc2c5e27df7edbcafba93480a5ae0afcc6fb905f095e423482e"


@tagged("post_install", "-at_install", "walvy")
class TestHmacSigner(BaseCase):

    def test_contract_vector(self):
        self.assertEqual(hmac_signer.body_sha256(BODY), SHA)
        self.assertEqual(hmac_signer.compute_signature(SECRET, TS, RID, "POST", PATH, BODY), SIG)

    def test_serialize_compact(self):
        body = hmac_signer.serialize_payload(
            {"event_type": "beneficiary.activated", "odoo_beneficiary_id": 1501,
             "walvy_beneficiary_id": "ben_01HZXA3M5R"})
        self.assertEqual(body, BODY)

    def _headers(self, **over):
        h = {
            hmac_signer.HEADER_KEY_ID: "k1",
            hmac_signer.HEADER_TIMESTAMP: str(TS),
            hmac_signer.HEADER_REQUEST_ID: RID,
            hmac_signer.HEADER_SIGNATURE: SIG,
        }
        h.update(over)
        return h

    def test_verify_ok(self):
        key_id, rid, ts = hmac_signer.verify_request(
            self._headers(), "POST", PATH, BODY, {"k1": SECRET}, now=TS + 10)
        self.assertEqual((key_id, rid, ts), ("k1", RID, TS))

    def test_verify_errors(self):
        cases = [
            (self._headers(**{hmac_signer.HEADER_KEY_ID: "otra"}), BODY, TS, "UNKNOWN_KEY"),
            (self._headers(), BODY, TS + 300, "TIMESTAMP_OUT_OF_RANGE"),
            (self._headers(), BODY + b" ", TS, "INVALID_SIGNATURE"),
        ]
        for headers, body, now, code in cases:
            with self.assertRaises(hmac_signer.SignatureError) as ctx:
                hmac_signer.verify_request(headers, "POST", PATH, body, {"k1": SECRET}, now=now)
            self.assertEqual(ctx.exception.code, code)

    def test_rotation_two_keys(self):
        keys = {"old": SECRET, "new": "otra-clave"}
        hmac_signer.verify_request(self._headers(**{hmac_signer.HEADER_KEY_ID: "old"}),
                                   "POST", PATH, BODY, keys, now=TS)
