"""
Consistent API error handling.

Every error response from the API has the same envelope:

    { "error": { "code": <int>, "message": <str>, "details": <dict|list|null> } }

so clients (including our frontend) can handle failures uniformly.
"""
import logging

from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("pulse.api")


def consistent_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        # Unhandled exception → let Django return 500; log it with context.
        logger.exception("Unhandled API exception in %s", context.get("view"))
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail and len(detail) == 1:
        message = str(detail["detail"])
        details = None
    else:
        message = "Validation failed." if response.status_code == 400 else "Request failed."
        details = detail

    response.data = {
        "error": {
            "code": response.status_code,
            "message": message,
            "details": details,
        }
    }
    return response
