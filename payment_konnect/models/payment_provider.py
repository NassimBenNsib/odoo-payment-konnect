import logging

import requests
from werkzeug.urls import url_join

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment_konnect import const


_logger = logging.getLogger(__name__)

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

    _sql_constraints = [(
        'konnect_lifespan_positive',
        'CHECK(konnect_lifespan >= 0)',
        "The Konnect payment lifespan cannot be negative.",
    )]

    # === BUSINESS METHODS === #

    @api.model
    def _get_compatible_providers(self, *args, currency_id=None, is_validation=False, **kwargs):
        """Override of `payment` to hide Konnect for the currencies it does not take, and for
        validation operations: Konnect cannot save payment details, so it cannot authorize an amount
        of zero."""
        providers = super()._get_compatible_providers(
            *args, currency_id=currency_id, is_validation=is_validation, **kwargs
        )
        currency = self.env['res.currency'].browse(currency_id).exists()
        if is_validation or (currency and currency.name not in const.SUPPORTED_CURRENCIES):
            providers = providers.filtered(lambda p: p.code != 'konnect')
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

    def _konnect_api_url(self, endpoint):
        """Return the URL of a Konnect endpoint: the sandbox while the provider is in test mode."""
        self.ensure_one()
        base_url = const.SANDBOX_URL if self.state == 'test' else const.PRODUCTION_URL
        return url_join(base_url, endpoint)

    def _konnect_make_request(self, method, endpoint, json=None):
        """Send a request to the Konnect API with the provider's API key.

        Note: self.ensure_one()

        :param str method: The HTTP method of the request.
        :param str endpoint: The endpoint, relative to the API address.
        :param dict json: The JSON body of the request.
        :return: The JSON content of the answer.
        :raise ValidationError: If Konnect cannot be reached, refuses the request or does not
                                answer with JSON.
        """
        self.ensure_one()
        url = self._konnect_api_url(endpoint)
        try:
            response = requests.request(
                method, url, json=json, headers={'x-api-key': self.sudo().konnect_api_key}, timeout=10,
            )
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            _logger.exception("Unable to reach Konnect at %s.", url)
            raise ValidationError(_("Could not establish the connection to the payment provider."))
        if not response.ok:
            raise ValidationError(_(
                "The payment provider rejected the request.\n%s", self._konnect_error_message(response)
            ))
        try:
            return response.json()
        except ValueError:
            raise ValidationError(_("Konnect sent an answer that Odoo cannot read."))

    def _konnect_error_message(self, response):
        """Return Konnect's error message from a failed answer."""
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
