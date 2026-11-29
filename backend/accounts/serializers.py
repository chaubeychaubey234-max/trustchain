from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import UserProfile
from .services import ensure_profile_and_wallet

User = get_user_model()


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ["display_name", "bio", "ethereum_address", "auto_refresh", "compact_hashes", "updated_at"]
        read_only_fields = ["updated_at"]


class UserSerializer(serializers.ModelSerializer):
    profile = ProfileSerializer()
    wallet_address = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "date_joined", "is_staff", "profile", "wallet_address"]
        read_only_fields = ["id", "username", "date_joined", "is_staff", "wallet_address"]

    def get_wallet_address(self, user):
        wallet = getattr(user, "wallet", None)
        return wallet.address if wallet else None

    def validate_email(self, value):
        if User.objects.exclude(pk=self.instance.pk if self.instance else None).filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already registered.")
        return value.lower()

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", None)
        if "email" in validated_data:
            instance.email = validated_data["email"]
            instance.save(update_fields=["email"])
        if profile_data:
            profile, _ = UserProfile.objects.get_or_create(user=instance)
            for key, value in profile_data.items():
                setattr(profile, key, value)
            profile.full_clean()
            profile.save()
        return instance


class RegisterSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r"^[A-Za-z0-9_.-]{3,30}$",
        error_messages={"invalid": "Use 3-30 letters, numbers, dots, dashes or underscores."},
    )
    email = serializers.EmailField()
    display_name = serializers.CharField(max_length=60, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email is already registered.")
        return value.lower()

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        validate_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs


class LoginSerializer(TokenObtainPairSerializer):
    """JWT login that also guarantees the user has a profile and wallet."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["sv"] = user.session_version  # session version, see accounts/authentication.py
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        ensure_profile_and_wallet(self.user, attrs["password"])
        self.user.refresh_from_db()
        data["user"] = UserSerializer(self.user).data
        return data


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["old_password"]):
            raise serializers.ValidationError({"old_password": "Current password is incorrect."})
        if attrs["old_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current one."})
        validate_password(attrs["new_password"], user)
        return attrs
