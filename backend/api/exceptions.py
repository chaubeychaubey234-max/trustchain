"""Consistent JSON error responses: {"detail": str, "code": str, "errors": {...}}."""
import logging

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from trustchain.errors import DomainError

log = logging.getLogger("trustchain.api")


def _first_message(errors):
    if isinstance(errors, dict):
        for key, value in errors.items():
            message = _first_message(value)
            if message:
                return message if key in ("non_field_errors", "detail") else f"{key.replace('_', ' ').capitalize()}: {message}"
    if isinstance(errors, list) and errors:
        return _first_message(errors[0])
    if isinstance(errors, str):
        return errors
    return None


def exception_handler(exc, context):
    if isinstance(exc, DomainError):
        payload = {"detail": exc.message, "code": exc.code}
        if exc.details:
            payload["errors"] = exc.details
        return Response(payload, status=exc.status_code)

    response = drf_exception_handler(exc, context)
    if response is None:
        log.exception("Unhandled API error", exc_info=exc)
        return Response(
            {"detail": "Unexpected server error. Check the Django console for details.", "code": "server_error"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if isinstance(exc, ValidationError):
        response.data = {
            "detail": _first_message(response.data) or "Invalid input.",
            "code": "invalid_input",
            "errors": response.data,
        }
    elif isinstance(response.data, dict) and "detail" in response.data:
        response.data["code"] = getattr(exc, "default_code", "error")
    return response
