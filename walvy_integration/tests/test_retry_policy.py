from odoo.tests import tagged
from odoo.tests.common import BaseCase

from ..services import retry_policy as rp


@tagged("post_install", "-at_install", "walvy")
class TestRetryPolicy(BaseCase):

    def test_classify(self):
        self.assertEqual(rp.classify(200), rp.DONE)
        self.assertEqual(rp.classify(201), rp.DONE)
        self.assertEqual(rp.classify(None), rp.RETRY)
        self.assertEqual(rp.classify(429), rp.RETRY)
        self.assertEqual(rp.classify(503), rp.RETRY)
        self.assertEqual(rp.classify(409, "REQUEST_IN_PROGRESS"), rp.RETRY)
        for status in (400, 401, 403, 404, 409, 422):
            self.assertEqual(rp.classify(status), rp.FAILED)

    def test_backoff(self):
        delays = [rp.next_delay(n) for n in range(1, 7)]
        self.assertEqual(delays, [60, 300, 900, 3600, 14400, None])
        self.assertEqual(rp.next_delay(1, retry_after="120"), 120)
        self.assertEqual(rp.parse_backoff("1,2"), (1, 2))
        self.assertEqual(rp.parse_backoff("x"), rp.DEFAULT_BACKOFF)
