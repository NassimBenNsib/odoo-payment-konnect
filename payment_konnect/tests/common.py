from odoo.addons.payment.tests.common import PaymentCommon


class KonnectCommon(PaymentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Run the real `_process`: these tests check how Konnect payments update transactions.
        cls.enable_process_patcher = False

        cls.konnect = cls._prepare_provider('konnect', update_values={
            'konnect_api_key': 'test-api-key',
            'konnect_wallet_id': 'wallet-1',
        })
        cls.provider = cls.konnect
        cls.payment_ref = '6578a1b2c3d4e5f6a7b8c9d0'

        # PaymentCommon pays 1111.11 EUR, which is 111111 centimes at Konnect.
        cls.payment_data = {
            'id': cls.payment_ref,
            'status': 'completed',
            'amount': 111111,
            'reachedAmount': 111111,
            'token': 'EUR',
            'orderId': cls.reference,
            'receiverWallet': {'_id': 'wallet-1'},
            'expirationDate': '2099-01-01T00:00:00.000Z',
        }
