from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle


class ScopedThrottle(ScopedRateThrottle):
    """Scoped throttle (e.g. login, faucet) that is disabled while running tests."""

    def allow_request(self, request, view):
        if settings.TESTING:
            return True
        return super().allow_request(request, view)
