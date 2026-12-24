from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_konnect.controllers.main import KonnectController
from odoo.addons.payment_konnect.tests.common import KonnectCommon

SEND = 'odoo.addons.payment.models.payment_provider.PaymentProvider._send_api_request'


@tagged('post_install', '-at_install')
class TestPaymentTransaction(KonnectCommon):

    def _render(self, tx, response):
        with patch(SEND, return_value=response) as send:
            values = tx.with_context(payment_safe_write=True)._get_specific_rendering_values({})
        return values, send

    def test_init_payment_request(self):
        tx = self._create_transaction('redirect')
        values, send = self._render(tx, {
            'payUrl': 'https://gateway.sandbox.konnect.network/pay?payment_ref=abc',
            'paymentRef': 'abc',
        })
        self.assertEqual(send.call_args.args[:2], ('POST', 'payments/init-payment'))
        body = send.call_args.kwargs['json']
        self.assertEqual(body['receiverWalletId'], 'wallet-1')
        self.assertEqual(body['amount'], 111111)
        self.assertEqual(body['token'], 'EUR')
        self.assertEqual(body['orderId'], tx.reference)
        self.assertEqual(body['type'], 'immediate')
        self.assertEqual(body['acceptedPaymentMethods'], ['wallet', 'bank_card', 'e-DINAR'])
        self.assertTrue(body['webhook'].endswith(KonnectController._webhook_url))
        self.assertNotIn('silentWebhook', body)
        self.assertEqual(tx.provider_reference, 'abc')
        self.assertEqual(values['api_url'], 'https://gateway.sandbox.konnect.network/pay')
        self.assertEqual(values['url_params'], {'payment_ref': 'abc'})

    def test_tnd_amount_is_sent_in_millimes(self):
        tnd = self.env.ref('base.TND')
        tnd.active = True
        tx = self._create_transaction('redirect', amount=10.5, currency_id=tnd.id)
        _values, send = self._render(tx, {'payUrl': 'https://x/pay?payment_ref=r', 'paymentRef': 'r'})
        self.assertEqual(send.call_args.kwargs['json']['amount'], 10500)
        self.assertEqual(send.call_args.kwargs['json']['token'], 'TND')

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_refused_request_sets_the_transaction_in_error(self):
        tx = self._create_transaction('redirect')
        with patch(SEND, side_effect=ValidationError('Amount is invalid')):
            values = tx.with_context(payment_safe_write=True)._get_specific_rendering_values({})
        self.assertEqual(values, {})
        self.assertEqual(tx.state, 'error')

    def test_completed_payment_confirms_the_transaction(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(self.payment_data)
        self.assertEqual(tx.state, 'done')

    def test_pending_payment_keeps_it_pending(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, status='pending', reachedAmount=0))
        self.assertEqual(tx.state, 'pending')

    def test_expired_payment_cancels_it(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace('+00:00', 'Z')
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, status='pending', expirationDate=past))
        self.assertEqual(tx.state, 'cancel')

    @mute_logger('odoo.addons.payment_konnect.models.payment_transaction')
    def test_payment_to_another_wallet_is_refused(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, receiverWallet='attacker-wallet'))
        self.assertNotEqual(tx.state, 'done')
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment_konnect.models.payment_transaction')
    def test_payment_for_another_order_is_refused(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, orderId='SO999'))
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_smaller_amount_is_refused(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, amount=100, reachedAmount=100))
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_other_currency_is_refused(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, token='USD'))
        self.assertEqual(tx.state, 'error')

    def test_redirect_form_keeps_the_payment_ref(self):
        tx = self._create_transaction('redirect')
        response = {
            'payUrl': 'https://gateway.sandbox.konnect.network/pay?payment_ref=abc123',
            'paymentRef': 'abc123',
        }
        with patch(SEND, return_value=response):
            processing_values = tx._get_processing_values()
        form = self._extract_values_from_html_form(processing_values['redirect_form_html'])
        self.assertEqual(form['action'], 'https://gateway.sandbox.konnect.network/pay')
        self.assertEqual(form['method'], 'get')
        self.assertEqual(form['inputs'], {'payment_ref': 'abc123'})

    @mute_logger('odoo.addons.payment.models.payment_transaction', 'odoo.addons.payment_konnect.models.payment_transaction')
    def test_wrong_amount_stays_refused_when_processed_again(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        wrong = dict(self.payment_data, amount=100, reachedAmount=100)
        tx.with_context(payment_safe_write=True)._process(wrong)
        tx.with_context(payment_safe_write=True)._process(wrong)
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment.models.payment_transaction', 'odoo.addons.payment_konnect.models.payment_transaction')
    def test_wrong_currency_stays_refused_when_processed_again(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        wrong = dict(self.payment_data, token='USD')
        tx.with_context(payment_safe_write=True)._process(wrong)
        tx.with_context(payment_safe_write=True)._process(wrong)
        self.assertEqual(tx.state, 'error')

    def test_payment_completed_after_expiry_cancel_is_confirmed(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace('+00:00', 'Z')
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, status='pending', reachedAmount=0, expirationDate=past))
        self.assertEqual(tx.state, 'cancel')
        tx.with_context(payment_safe_write=True)._process(self.payment_data)
        self.assertEqual(tx.state, 'done')

    def test_partly_paid_payment_stays_pending(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, reachedAmount=50000))
        self.assertEqual(tx.state, 'pending')

    def test_wallet_as_plain_string_is_accepted(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, receiverWallet='wallet-1'))
        self.assertEqual(tx.state, 'done')

    def test_tnd_payment_is_confirmed(self):
        tnd = self.env.ref('base.TND')
        tnd.active = True
        tx = self._create_transaction(
            'redirect', amount=10.5, currency_id=tnd.id, provider_reference=self.payment_ref,
        )
        tx.with_context(payment_safe_write=True)._process(dict(self.payment_data, amount=10500, reachedAmount=10500, token='TND'))
        self.assertEqual(tx.state, 'done')

    @mute_logger('odoo.addons.payment.models.payment_transaction', 'odoo.addons.payment_konnect.models.payment_transaction')
    def test_missing_amounts_do_not_crash(self):
        tx = self._create_transaction('redirect', provider_reference=self.payment_ref)
        data = dict(self.payment_data)
        del data['amount'], data['reachedAmount']
        tx.with_context(payment_safe_write=True)._process(data)
        tx.with_context(payment_safe_write=True)._process(data)
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment.models.payment_transaction', 'odoo.addons.payment_konnect.models.payment_transaction')
    def test_odd_init_response_sets_the_transaction_in_error(self):
        tx = self._create_transaction('redirect')
        with patch(SEND, return_value={'unexpected': True}):
            values = tx.with_context(payment_safe_write=True)._get_specific_rendering_values({})
        self.assertEqual(values, {})
        self.assertEqual(tx.state, 'error')
