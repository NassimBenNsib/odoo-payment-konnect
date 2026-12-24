<p align="center"><img src="assets/banner.png" alt="odoo-payment-konnect" width="100%"></p>

# odoo-payment-konnect

[![CI](https://github.com/NassimBenNsib/odoo-payment-konnect/actions/workflows/ci.yml/badge.svg)](https://github.com/NassimBenNsib/odoo-payment-konnect/actions/workflows/ci.yml)
![Odoo 19](https://img.shields.io/badge/Odoo-19.0-714B67)
![License LGPL-3](https://img.shields.io/badge/license-LGPL--3-blue)

A [Konnect](https://konnect.network) payment provider for **Odoo 19**. Your customers pay with a bank card, e-DINAR or their Konnect wallet. They can pay in the eCommerce shop, from a quotation or sales order in the customer portal, or from a payment link on an invoice.

The module is called `payment_konnect`. It works like the payment providers that ship with Odoo, such as Flutterwave or Mollie. The customer goes to the Konnect payment page and comes back to Odoo. Odoo then confirms the order only after checking the payment with Konnect itself.

> This is an unofficial community module. It is not made or supported by Konnect or by Odoo S.A.

## Odoo versions

Each Odoo version has its own branch. Use the one that matches your Odoo:

| Odoo | Branch | Module version |
| --- | --- | --- |
| 20.0 | [`20.0`](https://github.com/NassimBenNsib/odoo-payment-konnect/tree/20.0) | 20.0.1.0.0 |
| 19.0 | [`19.0`](https://github.com/NassimBenNsib/odoo-payment-konnect/tree/19.0) (also `main`) | 19.0.1.0.0 |
| 18.0 | [`18.0`](https://github.com/NassimBenNsib/odoo-payment-konnect/tree/18.0) | 18.0.1.0.0 |
| 17.0 | [`17.0`](https://github.com/NassimBenNsib/odoo-payment-konnect/tree/17.0) | 17.0.1.0.0 |
| 16.0 | [`16.0`](https://github.com/NassimBenNsib/odoo-payment-konnect/tree/16.0) | 16.0.1.0.0 |

This is the `main` branch, which holds the Odoo 19 version.

## What it does

- **Redirect checkout.** Odoo creates the payment at Konnect and sends the customer to Konnect's page. Konnect brings the customer back to the Odoo payment status page.
- **Webhook updates.** Konnect calls Odoo whenever the payment changes, so the order is confirmed even if the customer closes the tab before coming back.
- **TND, EUR and USD.** Amounts go to Konnect in millimes for TND and in cents for EUR and USD, as Konnect expects.
- **Sandbox and production.** *Test Mode* uses the Konnect sandbox and *Enabled* uses production, with no other setting to change.
- **Your choice of methods.** You can turn the Konnect wallet, bank cards and e-DINAR on or off. You can also set how long the payment page stays open and pick a light or dark page.
- **Expired payments are cancelled.** If Konnect reports a payment that is still unpaid after its time ran out, Odoo marks the transaction as cancelled. Odoo does not poll Konnect, so a payment the customer simply abandons stays *pending* until Konnect calls again. If Konnect completes a payment after Odoo cancelled it, Odoo still confirms it, because the customer has paid.

## How a payment is checked

When Konnect calls Odoo, the only thing the request carries is a payment reference. Odoo trusts nothing else in it:

1. The reference must look like a Konnect reference, and it must belong to a transaction this Odoo created. Any other reference is ignored without a call to Konnect.
2. Odoo reads the payment again from the Konnect API with your API key.
3. The payment must have been paid **to your wallet**, for **this transaction's reference**, in **the same currency**, for **the same amount**. Otherwise the transaction goes to error and is never confirmed.

These checks run on every call, not only the first one. Someone who copies the return link, reloads it, or sends Odoo a reference from another merchant's payment cannot confirm an order.

## Install

1. Take the branch for your Odoo version (see above) and copy its `payment_konnect` folder into your Odoo addons path. If you use Odoo.sh, add this repository as a submodule.
2. Restart Odoo, open **Apps**, click **Update Apps List**, search for *Konnect* and install **Payment Provider: Konnect**.

The module depends only on `payment`. Install **eCommerce**, **Sales** or **Invoicing** as well, depending on where your customers will pay.

## Set it up

1. In the Konnect dashboard ([sandbox](https://dashboard.sandbox.konnect.network) or [production](https://dashboard.konnect.network)), copy your **API key** and your **wallet ID**.
2. In Odoo, go to **Accounting / Website › Configuration › Payment Providers** and open **Konnect**.
3. Paste the API key and the wallet ID.
4. Set **State** to **Test Mode** for the sandbox, or to **Enabled** for real payments, then publish the provider.
5. Make sure the currency of your sales (TND, EUR or USD) is active in Odoo. Konnect only shows up for those three currencies.

Konnect must be able to reach your Odoo over the internet. The webhook URL is built from `web.base.url`, so check that it is your public `https://` address.

```
https://your-odoo.example.com/payment/konnect/webhook
```

There is nothing to copy into Konnect: Odoo sends this URL with every payment.

### Options

| Field | What it does |
| --- | --- |
| Konnect Wallet / Bank Card / e-DINAR | The payment methods offered on the Konnect page. All three are on by default. |
| Payment Lifespan (minutes) | How long the customer has to pay. Leave `0` to use Konnect's default. |
| Payment Page Theme | Light or dark Konnect page. |

## Try it in the sandbox

In Test Mode, pay with these Konnect sandbox cards:

| Card | Number | Expiry | CVC | Result |
| --- | --- | --- | --- | --- |
| Visa | 4509 2111 1111 1119 | 12/26 | 748 | Succeeds |
| MasterCard | 5440 2127 1111 1110 | 12/26 | 665 | Succeeds |
| MasterCard | 5471 2511 1111 1116 | 11/23 | 858 | Fails |

From Konnect's [environments page](https://docs.konnect.network/docs/en/overview/environments). If an expiry date has passed, check that page for new cards.

## What it does not do

- **Refunds.** Konnect's public API documents no refund call, so refund the customer from the Konnect dashboard.
- **Saved cards, manual capture and zero-amount checks.** Konnect does not offer them, so Odoo hides Konnect wherever they are needed, for example when a customer adds a payment method in the portal.
- **Fees added on top of the price.** Konnect can add its fee to what the customer pays, but then the paid amount no longer matches the order and Odoo would refuse the payment. The module therefore never asks Konnect to add its fee.

## Uninstall

Uninstalling the module deletes the Konnect provider if it has no transactions. If it has some, Odoo keeps the provider and its transactions, disabled. Installing the module again then creates a new Konnect provider, so delete or archive the old one.

## Development

The tests run in Odoo 19 and PostgreSQL 16 with Docker, the same way CI runs them:

```sh
docker compose -f tools/docker-compose.test.yml run --rm odoo
docker compose -f tools/docker-compose.test.yml down -v
```

The tests mock the Konnect API, so they need no account and no network. Run `down -v` between runs: a database that is still up keeps the module installed, and Odoo then runs no tests.

## License

[LGPL-3.0](LICENSE), like Odoo's own payment providers.

Konnect is a trademark of its owner, and Odoo is a trademark of Odoo S.A. Their names and logos are used here only to say what this module works with.
