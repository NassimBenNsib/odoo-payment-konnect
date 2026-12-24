# Changelog

## Unreleased

### Fixed

- Upgrading the module no longer switches its payment method off.

### Added

- Konnect payment provider for Odoo 20 (`payment_konnect` 20.0.1.0.0).
- Redirect checkout to the Konnect payment page, in TND, EUR and USD.
- Webhook and customer return at `/payment/konnect/webhook`. Every update reads the payment again from the Konnect API and checks the wallet, the order reference, the currency and the amount.
- The Konnect sandbox is used while Live is off, and production when it is on.
- Settings for the payment methods (wallet, bank card, e-DINAR), the payment lifespan and the page theme.
- Unpaid payments that Konnect reports after they expire are cancelled. A payment completed after that is still confirmed.
- The wallet, order reference, amount and currency are checked on every update, so a refused payment stays refused when Konnect or the customer calls again.
