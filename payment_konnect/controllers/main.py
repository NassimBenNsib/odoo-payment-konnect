import re

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

from odoo.addons.payment.logging import get_payment_logger
from odoo.addons.payment_konnect import const


_logger = get_payment_logger(__name__)


class KonnectController(http.Controller):
    # Konnect calls this URL when the payment changes and also sends the customer back to it, so it
    # is both the webhook and the return URL.
    _webhook_url = '/payment/konnect/webhook'

    @http.route(_webhook_url, type='http', methods=['GET'], auth='public', csrf=False, save_session=False)
    def konnect_webhook(self, payment_ref=None, **_kwargs):
        """Update the transaction of a Konnect payment, then show the payment status page.

        Nothing in the request is trusted: the payment reference is only used to find a
        transaction Odoo created, and the payment itself is read again from Konnect with the
        provider's API key.

        :param str payment_ref: The reference of the Konnect payment.
        """
        if payment_ref and re.fullmatch(const.PAYMENT_REF_PATTERN, payment_ref):
            tx_sudo = request.env['payment.transaction'].sudo().search([
                ('provider_code', '=', 'konnect'),
                ('provider_reference', '=', payment_ref),
            ], limit=1)
            if tx_sudo:
                try:
                    content = tx_sudo._send_api_request('GET', f'payments/{payment_ref}')
                    payment = content.get('payment') if isinstance(content, dict) else None
                    if isinstance(payment, dict):
                        tx_sudo._process('konnect', payment)
                    else:
                        _logger.warning("Konnect sent an unreadable payment for %s.", tx_sudo.reference)
                except ValidationError:
                    _logger.exception("Could not update transaction %s from Konnect.", tx_sudo.reference)
            else:
                _logger.warning("Received a Konnect payment that matches no transaction.")
        else:
            _logger.warning("Received a Konnect notification without a valid payment reference.")
        return request.redirect('/payment/status')
