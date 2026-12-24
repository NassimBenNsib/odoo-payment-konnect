-- disable konnect payment provider
UPDATE payment_provider
   SET konnect_api_key = NULL;
