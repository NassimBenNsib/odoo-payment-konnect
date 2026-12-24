import re
from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_konnect import const
from odoo.addons.payment_konnect.tests.common import KonnectCommon

REQUEST = 'odoo.addons.payment_konnect.models.payment_provider.requests.request'


@tagged('post_install', '-at_install')
class TestPaymentProvider(KonnectCommon):

    def test_supported_currencies_are_tnd_eur_usd(self):
        names = set(self.konnect.with_context(active_test=False)._get_supported_currencies().mapped('name'))
        self.assertEqual(names, {'TND', 'EUR', 'USD'})

    def test_hidden_for_unsupported_currency_and_validation(self):
        gbp = self.env.ref('base.GBP')
        providers = self.env['payment.provider'].sudo()._get_compatible_providers(
            self.company.id, self.partner.id, self.amount, currency_id=gbp.id,
        )
        self.assertNotIn(self.konnect, providers)
        providers = self.env['payment.provider'].sudo()._get_compatible_providers(
            self.company.id, self.partner.id, 0.0, currency_id=self.currency.id, is_validation=True,
        )
        self.assertNotIn(self.konnect, providers)

    def test_accepted_methods(self):
        self.assertEqual(self.konnect._konnect_accepted_methods(), ['wallet', 'bank_card', 'e-DINAR'])
        self.konnect.konnect_accept_wallet = False
        self.assertEqual(self.konnect._konnect_accepted_methods(), ['bank_card', 'e-DINAR'])

    def test_konnect_is_the_default_payment_method(self):
        self.assertEqual(self.konnect._get_default_payment_method_codes(), {'konnect'})

    # === REQUEST HELPER === #

    def _response(self, content=None, status=200, text=''):
        response = MagicMock(ok=status < 400, status_code=status, text=text)
        if content is ValueError:
            response.json.side_effect = ValueError
        else:
            response.json.return_value = content
        return response

    def test_test_mode_uses_the_sandbox(self):
        self.assertEqual(self.konnect._konnect_api_url('payments/init-payment'), const.SANDBOX_URL + 'payments/init-payment')
        self.konnect.state = 'enabled'
        self.assertEqual(self.konnect._konnect_api_url('payments/x'), const.PRODUCTION_URL + 'payments/x')

    def test_api_key_header(self):
        with patch(REQUEST, return_value=self._response({'payUrl': 'x'})) as request:
            content = self.konnect._konnect_make_request('POST', 'payments/init-payment', json={'a': 1})
        self.assertEqual(content, {'payUrl': 'x'})
        self.assertEqual(request.call_args.args[:2], ('POST', const.SANDBOX_URL + 'payments/init-payment'))
        self.assertEqual(request.call_args.kwargs['headers'], {'x-api-key': 'test-api-key'})
        self.assertEqual(request.call_args.kwargs['json'], {'a': 1})
        self.assertEqual(request.call_args.kwargs['timeout'], 10)

    def test_konnect_error_message_is_shown(self):
        refused = {'errors': [{'code': 'INVALID_AMOUNT', 'message': 'Amount is invalid'}]}
        with patch(REQUEST, return_value=self._response(refused, status=400)):
            with self.assertRaisesRegex(ValidationError, re.escape('Amount is invalid (INVALID_AMOUNT)')):
                self.konnect._konnect_make_request('POST', 'payments/init-payment', json={})
        with patch(REQUEST, return_value=self._response(ValueError, status=502, text='Bad Gateway')):
            with self.assertRaisesRegex(ValidationError, 'Bad Gateway'):
                self.konnect._konnect_make_request('GET', 'payments/x')

    def test_unreadable_answer_raises(self):
        with patch(REQUEST, return_value=self._response(ValueError, text='<html>')):
            with self.assertRaises(ValidationError):
                self.konnect._konnect_make_request('GET', 'payments/x')

    @mute_logger('odoo.addons.payment_konnect.models.payment_provider')
    def test_unreachable_konnect_raises(self):
        with patch(REQUEST, side_effect=requests.exceptions.Timeout):
            with self.assertRaises(ValidationError):
                self.konnect._konnect_make_request('GET', 'payments/x')

    def test_payment_method_survives_a_module_upgrade(self):
        # An upgrade must not reload the method record, which would switch it off again.
        xmlid = self.env['ir.model.data'].search([
            ('module', '=', 'payment_konnect'), ('name', '=', 'payment_method_konnect'),
        ])
        self.assertTrue(xmlid.noupdate)
