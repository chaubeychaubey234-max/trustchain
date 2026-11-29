from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken

SESSION_CLAIM = "sv"


def tokens_for(user) -> dict:
    """Issue a refresh/access pair bound to the user's current session version."""
    refresh = RefreshToken.for_user(user)
    refresh[SESSION_CLAIM] = user.session_version
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


class TrustChainJWTAuthentication(JWTAuthentication):
    """JWT authentication that rejects tokens from sessions ended by a password change."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if int(validated_token.get(SESSION_CLAIM, 0)) != user.session_version:
            raise InvalidToken({"detail": "Your session ended because the password was changed. Log in again.", "code": "session_revoked"})
        return user
