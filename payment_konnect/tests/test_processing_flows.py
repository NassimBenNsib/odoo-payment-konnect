from unittest.mock import patch

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.payment_konnect.controllers.main import KonnectController
from odoo.addons.payment_konnect.tests.common import KonnectCommon

SEND = 'odoo.addons.payment.models.payment_provider.PaymentProvider._send_api_request'


@tagged('post_install', '-at_install')
class TestProcessingFlows(KonnectCommon, PaymentHttpCommon):

    @mute_logger('odoo.addons.payment_konnect.controllers.main')
    def test_return_reads_the_payment_again_and_confirms(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        url = self._build_url(KonnectController._webhook_url)
        with patch(SEND, return_value={'payment': self.payment_data}) as send:
            response = self._make_http_get_request(url, params={'payment_ref': self.payment_ref})
        self.assertEqual(send.call_args.args[:2], ('GET', f'payments/{self.payment_ref}'))
        self._run_processing()
        self.assertEqual(tx.state, 'done')
        self.assertTrue(response.url.endswith('/payment/status'))

    @mute_logger('odoo.addons.payment_konnect.controllers.main')
    def test_unknown_payment_ref_is_ignored(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        url = self._build_url(KonnectController._webhook_url)
        with patch(SEND) as send:
            response = self._make_http_get_request(url, params={'payment_ref': 'someone-elses-payment'})
        send.assert_not_called()
        self._run_processing()
        self.assertEqual(tx.state, 'draft')
        self.assertEqual(response.status_code, 200)

    @mute_logger('odoo.addons.payment_konnect.controllers.main')
    def test_malformed_payment_ref_is_ignored(self):
        url = self._build_url(KonnectController._webhook_url)
        with patch(SEND) as send:
            self._make_http_get_request(url, params={'payment_ref': '../../payments'})
        send.assert_not_called()

    @mute_logger('odoo.addons.payment_konnect.controllers.main')
    def test_konnect_unreachable_leaves_the_transaction(self):
        from odoo.exceptions import ValidationError
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        url = self._build_url(KonnectController._webhook_url)
        with patch(SEND, side_effect=ValidationError('down')):
            self._make_http_get_request(url, params={'payment_ref': self.payment_ref})
        self._run_processing()
        self.assertEqual(tx.state, 'draft')

    @mute_logger('odoo.addons.payment_konnect.controllers.main')
    def test_odd_konnect_answer_still_shows_the_status_page(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        url = self._build_url(KonnectController._webhook_url)
        with patch(SEND, return_value='not json'):
            response = self._make_http_get_request(url, params={'payment_ref': self.payment_ref})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith('/payment/status'))
        self._run_processing()
        self.assertEqual(tx.state, 'draft')
