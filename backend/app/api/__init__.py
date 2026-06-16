"""app.api — FastAPI application: routes, request/response wiring, Lambda handler (Mangum).

Responsibility : expose HTTP endpoints; route requests to the correct adapter → engine → explainer;
                 return purchase-ready cart responses.
MUST NOT       : contain business logic, scoring, or LLM calls inline in route handlers.
                 /confirm MUST remain a mock — no real payment or fulfillment integration.
"""
