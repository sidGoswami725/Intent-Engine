"""app.identity — user identity resolution and purchase-history persistence.

Responsibility : resolve user_id from requests; read/write Users and Orders.

MUST NOT       : import app.engine, app.ai, or any model SDK.
                 No personalization logic here — this layer is pure data access.
"""
