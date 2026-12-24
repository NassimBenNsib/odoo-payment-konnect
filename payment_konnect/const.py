# Konnect API v2: https://docs.konnect.network
SANDBOX_URL = 'https://api.sandbox.konnect.network/api/v2/'
PRODUCTION_URL = 'https://api.konnect.network/api/v2/'

# Konnect takes amounts in millimes for TND and in cents for EUR and USD.
SUPPORTED_CURRENCIES = ('TND', 'EUR', 'USD')

DEFAULT_PAYMENT_METHOD_CODES = {'konnect'}

# Konnect payment references are Mongo-style ids. Anything else on the return URL is ignored
# before it reaches the API.
PAYMENT_REF_PATTERN = r'^[A-Za-z0-9_-]{1,64}$'

PAYMENT_STATUS_MAPPING = {
    'done': ('completed',),
    'pending': ('pending',),
    'cancel': ('expired', 'canceled', 'cancelled'),
    'error': ('failed', 'failed_payment', 'rejected'),
}
