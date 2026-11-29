from django.contrib.auth import get_user_model
from django.db import transaction as db_transaction

from wallet.services import create_wallet, rekey_wallet

from .models import UserProfile

User = get_user_model()


@db_transaction.atomic
def register_user(*, username: str, email: str, password: str, display_name: str = "") -> User:
    """Create the user, their profile and their MyCoin wallet in one atomic step."""
    user = User.objects.create_user(username=username, email=email, password=password)
    UserProfile.objects.create(user=user, display_name=display_name or username)
    create_wallet(user, password)
    return user


def ensure_profile_and_wallet(user, password: str) -> None:
    """Accounts created outside the API (e.g. createsuperuser) get a wallet on first login."""
    UserProfile.objects.get_or_create(user=user, defaults={"display_name": user.username})
    create_wallet(user, password)


@db_transaction.atomic
def change_password(user, old_password: str, new_password: str) -> None:
    """Change the password, re-encrypt the wallet key and end every existing session."""
    from django.db.models import F
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    from wallet.models import Wallet

    wallet = Wallet.objects.select_for_update().filter(user=user).first()
    if wallet is not None:
        rekey_wallet(wallet, old_password, new_password)
    user.set_password(new_password)
    user.session_version = F("session_version") + 1
    user.save(update_fields=["password", "session_version"])
    user.refresh_from_db(fields=["session_version"])
    for token in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=token)
