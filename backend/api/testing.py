"""Helpers shared by the test suites."""
from rest_framework.test import APIClient

from accounts.services import register_user

PASSWORD = "Str0ng!Passw0rd"


def make_user(username="alice", password=PASSWORD, **extra):
    return register_user(username=username, email=f"{username}@example.com", password=password, **extra)


def client_for(user):
    from accounts.authentication import tokens_for

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens_for(user)['access']}")
    return client


def fund(user, blocks=1):
    """Mine blocks so the user's wallet receives real block rewards."""
    from blockchain.services import mine_block

    for _ in range(blocks):
        mine_block(user.wallet)
    user.wallet.refresh_from_db()
    return user.wallet
