from unittest.mock import MagicMock

from odoo.tests import tagged

from odoo.addons.payment_konnect import const
from odoo.addons.payment_konnect.tests.common import KonnectCommon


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

    def test_test_mode_uses_the_sandbox(self):
        self.assertEqual(
            self.konnect._build_request_url('payments/init-payment'),
            const.SANDBOX_URL + 'payments/init-payment',
        )
        self.konnect.state = 'enabled'
        self.assertEqual(self.konnect._build_request_url('payments/x'), const.PRODUCTION_URL + 'payments/x')

    def test_api_key_header(self):
        headers = self.konnect._build_request_headers('POST', 'payments/init-payment', {})
        self.assertEqual(headers['x-api-key'], 'test-api-key')

    def test_konnect_error_message_is_shown(self):
        response = MagicMock()
        response.json.return_value = {'errors': [{'code': 'INVALID_AMOUNT', 'message': 'Amount is invalid'}]}
        self.assertEqual(self.konnect._parse_response_error(response), 'Amount is invalid (INVALID_AMOUNT)')
        response.json.side_effect = ValueError
        response.text = 'Bad Gateway'
        self.assertEqual(self.konnect._parse_response_error(response), 'Bad Gateway')

    def test_accepted_methods(self):
        self.assertEqual(self.konnect._konnect_accepted_methods(), ['wallet', 'bank_card', 'e-DINAR'])
        self.konnect.konnect_accept_wallet = False
        self.assertEqual(self.konnect._konnect_accepted_methods(), ['bank_card', 'e-DINAR'])

    def test_konnect_is_the_default_payment_method(self):
        self.assertEqual(self.konnect._get_default_payment_method_codes(), {'konnect'})

    def test_payment_method_survives_a_module_upgrade(self):
        # An upgrade must not reload the method record, which would switch it off again.
        xmlid = self.env['ir.model.data'].search([
            ('module', '=', 'payment_konnect'), ('name', '=', 'payment_method_konnect'),
        ])
        self.assertTrue(xmlid.noupdate)
