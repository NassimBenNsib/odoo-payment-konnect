{
    'name': "Payment Provider: Konnect",
    'version': '17.0.1.0.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 350,
    'summary': "Take payments in Tunisia with Konnect: cards, e-DINAR and Konnect wallets.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'author': "Nassim Ben Nsib",
    'website': "https://github.com/NassimBenNsib/odoo-payment-konnect",
    'depends': ['payment'],
    'data': [
        'views/payment_konnect_templates.xml',
        'views/payment_provider_views.xml',

        'data/payment_method_data.xml',
        'data/payment_provider_data.xml',
    ],
    'images': ['static/description/banner.png'],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
