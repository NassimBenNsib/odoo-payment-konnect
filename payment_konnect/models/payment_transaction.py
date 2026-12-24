import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.tools import urls

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.const import CURRENCY_MINOR_UNITS
from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_konnect import const
from odoo.addons.payment_konnect.controllers.main import KonnectController


_logger = get_payment_logger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Override of `payment` to create the payment at Konnect and send the customer to its
        payment page.

        Note: self.ensure_one() from `_get_processing_values`
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'konnect':
            return res

        provider = self.provider_id
        first_name, last_name = payment_utils.split_partner_name(self.partner_name or '')
        payload = {
            'receiverWalletId': provider.konnect_wallet_id,
            'token': self.currency_id.name,
            'amount': payment_utils.to_minor_currency_units(self.amount, self.currency_id),
            'type': 'immediate',
            'description': self.reference,
            'acceptedPaymentMethods': provider._konnect_accepted_methods(),
            'checkoutForm': False,
            'orderId': self.reference,
            'webhook': urls.urljoin(provider.get_base_url(), KonnectController._webhook_url),
            'theme': provider.konnect_theme or 'light',
        }
        if provider.konnect_lifespan:
            payload['lifespan'] = provider.konnect_lifespan
        optional = {
            'firstName': first_name,
            'lastName': last_name,
            'email': self.partner_email,
            'phoneNumber': re.sub(r'[^\d+]', '', self.partner_phone or ''),
        }
        payload.update({key: value for key, value in optional.items() if value})

        try:
            content = self._send_api_request('POST', 'payments/init-payment', json=payload)
        except ValidationError as error:
            self._set_error(str(error))
            return {}

        pay_url_value = content.get('payUrl') if isinstance(content, dict) else None
        payment_ref = content.get('paymentRef') if isinstance(content, dict) else None
        if not (isinstance(pay_url_value, str) and isinstance(payment_ref, str)):
            self._set_error(self.env._("Konnect did not return a payment page."))
            return {}

        self.provider_reference = payment_ref
        # A GET form drops the query string of its action: pass the parameters as hidden inputs.
        pay_url = urlsplit(pay_url_value)
        return {
            'api_url': urlunsplit((pay_url.scheme, pay_url.netloc, pay_url.path, '', '')),
            'http_method': 'get',
            'url_params': dict(parse_qsl(pay_url.query)),
        }

    @api.model
    def _extract_reference(self, provider_code, payment_data):
        """Override of `payment` to read the reference Odoo sent as the order id."""
        if provider_code != 'konnect':
            return super()._extract_reference(provider_code, payment_data)
        return payment_data.get('orderId')

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to read the amount, which Konnect gives in minor units."""
        if self.provider_code != 'konnect':
            return super()._extract_amount_data(payment_data)

        currency_code = payment_data.get('token')
        precision_digits = CURRENCY_MINOR_UNITS.get(currency_code, 2)
        amount = payment_data.get('amount')
        return {
            'amount': amount / 10 ** precision_digits if isinstance(amount, (int, float)) else None,
            'currency_code': currency_code,
            'precision_digits': precision_digits,
        }

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction from the Konnect payment."""
        if self.provider_code != 'konnect':
            return super()._apply_updates(payment_data)

        receiver = payment_data.get('receiverWallet')
        if isinstance(receiver, dict):
            receiver = receiver.get('_id')
        if receiver != self.provider_id.konnect_wallet_id:
            _logger.warning(
                "Konnect payment %s for transaction %s was paid to another wallet.",
                self.provider_reference, self.reference,
            )
            self._set_error(self.env._("The Konnect payment was not made to this shop's wallet."))
            return
        if payment_data.get('orderId') != self.reference:
            _logger.warning(
                "Konnect payment %s does not belong to transaction %s.",
                self.provider_reference, self.reference,
            )
            self._set_error(self.env._("The Konnect payment belongs to another order."))
            return

        # `_process` checks the amount and currency only when they first go wrong: a transaction
        # already in error goes through to here. Check again, so that no call can confirm it.
        amount = payment_data.get('amount')
        reached_amount = payment_data.get('reachedAmount')
        if (
            payment_data.get('token') != self.currency_id.name
            or not isinstance(amount, (int, float))
            or amount != payment_utils.to_minor_currency_units(self.amount, self.currency_id)
        ):
            self._set_error(self.env._("The Konnect payment does not match the amount of the transaction."))
            return

        status = str(payment_data.get('status') or '').lower()
        if status in const.PAYMENT_STATUS_MAPPING['done']:
            if not isinstance(reached_amount, (int, float)) or reached_amount < amount:
                self._set_pending()
            else:
                # A transaction can be cancelled on expiry just before Konnect completes the
                # payment: the customer has paid, so confirm it anyway.
                self._set_done(extra_allowed_states=('cancel',))
        elif status in const.PAYMENT_STATUS_MAPPING['pending']:
            if self._konnect_has_expired(payment_data.get('expirationDate')):
                self._set_canceled(self.env._("The Konnect payment expired before it was paid."))
            else:
                self._set_pending()
        elif status in const.PAYMENT_STATUS_MAPPING['cancel']:
            self._set_canceled()
        elif status in const.PAYMENT_STATUS_MAPPING['error']:
            self._set_error(self.env._("Konnect refused the payment (status %s).", status))
        else:
            _logger.warning(
                "Received Konnect payment with unknown status %r for transaction %s.",
                status, self.reference,
            )

    @staticmethod
    def _konnect_has_expired(expiration_date):
        """Tell whether a Konnect expiration date (ISO 8601, UTC) has passed."""
        if not expiration_date:
            return False
        try:
            expires_at = datetime.fromisoformat(expiration_date.replace('Z', '+00:00'))
        except (TypeError, ValueError):
            return False
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at <= datetime.now(timezone.utc)
