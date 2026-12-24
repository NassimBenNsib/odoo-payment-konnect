from odoo import api, fields, models
from odoo.tools.urls import urljoin as url_join

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.const import REPORT_REASONS_MAPPING
from odoo.addons.payment_konnect import const


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(selection_add=[('konnect', "Konnect")], ondelete={'konnect': 'set default'})
    konnect_api_key = fields.Char(
        string="Konnect API Key",
        help="Your Konnect API key, from the Konnect dashboard.",
        required_if_provider='konnect',
        copy=False,
        groups='base.group_system',
    )
    konnect_wallet_id = fields.Char(
        string="Konnect Wallet ID",
        help="The Konnect wallet that receives the payments, from the Konnect dashboard.",
        required_if_provider='konnect',
        copy=False,
    )
    konnect_accept_wallet = fields.Boolean(string="Konnect Wallet", default=True)
    konnect_accept_bank_card = fields.Boolean(string="Bank Card", default=True)
    konnect_accept_edinar = fields.Boolean(string="e-DINAR", default=True)
    konnect_lifespan = fields.Integer(
        string="Payment Lifespan (minutes)",
        help="How long the customer has to pay on the Konnect page. Leave 0 to use Konnect's "
             "default.",
    )
    konnect_theme = fields.Selection(
        string="Payment Page Theme",
        selection=[('light', "Light"), ('dark', "Dark")],
        default='light',
    )

    _konnect_lifespan_positive = models.Constraint(
        'CHECK(konnect_lifespan >= 0)',
        "The Konnect payment lifespan cannot be negative.",
    )

    # === BUSINESS METHODS === #

    def _get_supported_currencies(self):
        """Override of `payment` to return the currencies Konnect takes."""
        supported_currencies = super()._get_supported_currencies()
        if self.code == 'konnect':
            supported_currencies = supported_currencies.filtered(
                lambda c: c.name in const.SUPPORTED_CURRENCIES
            )
        return supported_currencies

    def _get_default_payment_method_codes(self):
        """Override of `payment` to return the default payment method codes."""
        self.ensure_one()
        if self.code != 'konnect':
            return super()._get_default_payment_method_codes()
        return const.DEFAULT_PAYMENT_METHOD_CODES

    @api.model
    def _get_compatible_providers(self, *args, is_validation=False, report=None, **kwargs):
        """Override of `payment` to hide Konnect for validation operations: Konnect cannot save
        payment details, so it cannot authorize an amount of zero."""
        providers = super()._get_compatible_providers(
            *args, is_validation=is_validation, report=report, **kwargs
        )
        if is_validation:
            unfiltered_providers = providers
            providers = providers.filtered(lambda p: p.code != 'konnect')
            payment_utils.add_to_report(
                report,
                unfiltered_providers - providers,
                available=False,
                reason=REPORT_REASONS_MAPPING['validation_not_supported'],
            )
        return providers

    def _konnect_accepted_methods(self):
        """Return the payment methods Konnect offers on its page, as the API names them."""
        self.ensure_one()
        methods = []
        if self.konnect_accept_wallet:
            methods.append('wallet')
        if self.konnect_accept_bank_card:
            methods.append('bank_card')
        if self.konnect_accept_edinar:
            methods.append('e-DINAR')
        return methods

    # === REQUEST HELPERS === #

    def _build_request_url(self, endpoint, **kwargs):
        """Override of `payment` to use the sandbox while the provider is in test mode."""
        if self.code != 'konnect':
            return super()._build_request_url(endpoint, **kwargs)
        base_url = const.SANDBOX_URL if self.state == 'test' else const.PRODUCTION_URL
        return url_join(base_url, endpoint)

    def _build_request_headers(self, *args, **kwargs):
        """Override of `payment` to authenticate with the API key."""
        if self.code != 'konnect':
            return super()._build_request_headers(*args, **kwargs)
        return {'x-api-key': self.sudo().konnect_api_key}

    def _parse_response_error(self, response):
        """Override of `payment` to read Konnect's error message."""
        if self.code != 'konnect':
            return super()._parse_response_error(response)
        try:
            content = response.json()
        except ValueError:
            return response.text
        errors = content.get('errors') if isinstance(content, dict) else None
        if errors and isinstance(errors, list) and isinstance(errors[0], dict):
            message, code = errors[0].get('message'), errors[0].get('code')
            if message and code:
                return f"{message} ({code})"
            return message or code or response.text
        if isinstance(content, dict) and content.get('message'):
            return content['message']
        return response.text
