from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from api.throttling import ScopedThrottle

from .authentication import tokens_for

from .serializers import ChangePasswordSerializer, LoginSerializer, RegisterSerializer, UserSerializer
from .services import change_password, register_user


def _tokens_for(user):
    return tokens_for(user)


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = register_user(
            username=data["username"],
            email=data["email"],
            password=data["password"],
            display_name=data.get("display_name", ""),
        )
        return Response({"user": UserSerializer(user).data, **_tokens_for(user)}, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedThrottle]
    throttle_scope = "auth"


class LogoutView(APIView):
    def post(self, request):
        token = request.data.get("refresh")
        if not token:
            return Response({"detail": "A refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            refresh = RefreshToken(token)
        except TokenError:
            return Response({"detail": "Refresh token is invalid or already revoked."}, status=status.HTTP_400_BAD_REQUEST)
        if str(refresh.get("user_id")) != str(request.user.pk):
            return Response({"detail": "You can only log out your own session.", "code": "permission_denied"}, status=status.HTTP_403_FORBIDDEN)
        refresh.blacklist()
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        request.user.refresh_from_db()
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(APIView):
    throttle_classes = [ScopedThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        change_password(request.user, serializer.validated_data["old_password"], serializer.validated_data["new_password"])
        return Response(
            {
                "detail": "Password changed. Your wallet key was re-encrypted and your other sessions were logged out.",
                **_tokens_for(request.user),
            }
        )
