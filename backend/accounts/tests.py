from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from api.testing import PASSWORD, client_for, make_user
from wallet.services import unlock_private_key
from trustchain.errors import WalletLocked

User = get_user_model()


class RegistrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def register(self, **overrides):
        data = {
            "username": "alice",
            "email": "alice@example.com",
            "display_name": "Alice",
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        }
        data.update(overrides)
        return self.client.post("/api/auth/register/", data, format="json")

    def test_registration_creates_user_profile_wallet_and_tokens(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        user = User.objects.get(username="alice")
        self.assertEqual(user.profile.display_name, "Alice")
        self.assertTrue(user.wallet.address.startswith("MYC"))
        self.assertEqual(response.data["user"]["wallet_address"], user.wallet.address)
        self.assertNotEqual(user.password, PASSWORD)  # hashed, never plaintext
        self.assertTrue(user.check_password(PASSWORD))

    def test_duplicate_username_and_email_rejected(self):
        self.register()
        response = self.register(email="other@example.com")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data["errors"])
        response = self.register(username="alice2")
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data["errors"])

    def test_weak_or_mismatched_password_rejected(self):
        self.assertEqual(self.register(password="12345678", confirm_password="12345678").status_code, 400)
        self.assertEqual(self.register(confirm_password="different-Pass1!").status_code, 400)
        self.assertFalse(User.objects.exists())


class LoginTests(TestCase):
    def test_login_returns_tokens_and_user(self):
        make_user("bob")
        response = APIClient().post("/api/auth/login/", {"username": "bob", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertEqual(response.data["user"]["username"], "bob")

    def test_wrong_password_rejected(self):
        make_user("bob")
        response = APIClient().post("/api/auth/login/", {"username": "bob", "password": "wrong"}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_superuser_created_from_cli_gets_wallet_on_first_login(self):
        User.objects.create_superuser("admin", "admin@example.com", PASSWORD)
        response = APIClient().post("/api/auth/login/", {"username": "admin", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(User.objects.get(username="admin").wallet)

    def test_protected_routes_require_authentication(self):
        for url in ["/api/auth/me/", "/api/wallet/", "/api/transactions/", "/api/dashboard/", "/api/mining/status/"]:
            self.assertEqual(APIClient().get(url).status_code, 401, url)


class ProfileAndPasswordTests(TestCase):
    def setUp(self):
        self.user = make_user("carol")
        self.client = client_for(self.user)

    def test_update_profile(self):
        response = self.client.patch(
            "/api/auth/me/",
            {"profile": {"display_name": "Carol D", "bio": "Hi", "ethereum_address": "0x" + "ab" * 20}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["profile"]["display_name"], "Carol D")

    def test_invalid_ethereum_address_rejected(self):
        response = self.client.patch("/api/auth/me/", {"profile": {"ethereum_address": "0x123"}}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_change_password_reencrypts_wallet_key(self):
        new_password = "An0ther!Strong-Pass"
        before = self.user.wallet.encrypted_private_key
        response = self.client.post(
            "/api/auth/change-password/", {"old_password": PASSWORD, "new_password": new_password}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        wallet = self.user.wallet
        wallet.refresh_from_db()
        self.assertNotEqual(before, wallet.encrypted_private_key)
        unlock_private_key(wallet, new_password)  # works with the new password
        with self.assertRaises(WalletLocked):
            unlock_private_key(wallet, PASSWORD)

    def test_logout_blacklists_refresh_token(self):
        login = APIClient().post("/api/auth/login/", {"username": "carol", "password": PASSWORD}, format="json")
        refresh = login.data["refresh"]
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code, 205)
        response = APIClient().post("/api/auth/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 401)


class SessionSecurityTests(TestCase):
    """Expired tokens, rotation, logout ownership and session revocation on password change."""

    def setUp(self):
        self.user = make_user("dana")

    def login(self, password=PASSWORD, username="dana"):
        response = APIClient().post("/api/auth/login/", {"username": username, "password": password}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def bearer(self, access):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client

    def test_expired_access_token_rejected(self):
        from datetime import timedelta

        from rest_framework_simplejwt.tokens import AccessToken

        token = AccessToken.for_user(self.user)
        token.set_exp(lifetime=-timedelta(seconds=1))
        response = self.bearer(str(token)).get("/api/wallet/")
        self.assertEqual(response.status_code, 401)

    def test_tampered_access_token_rejected(self):
        access = self.login()["access"]
        header, payload, signature = access.split(".")
        forged = ".".join([header, payload, ("A" if signature[0] != "A" else "B") + signature[1:]])
        self.assertEqual(self.bearer(forged).get("/api/wallet/").status_code, 401)

    def test_refresh_rotation_blacklists_old_refresh_token(self):
        tokens = self.login()
        first = APIClient().post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertIn("refresh", first.data)
        replay = APIClient().post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(replay.status_code, 401)
        self.assertEqual(self.bearer(first.data["access"]).get("/api/wallet/").status_code, 200)

    def test_password_change_ends_all_other_sessions(self):
        other_session = self.login()
        acting = self.login()
        response = self.bearer(acting["access"]).post(
            "/api/auth/change-password/", {"old_password": PASSWORD, "new_password": "N3w!Secure-Pass"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        # old access tokens (both sessions) and old refresh tokens stop working
        self.assertEqual(self.bearer(other_session["access"]).get("/api/wallet/").status_code, 401)
        self.assertEqual(self.bearer(acting["access"]).get("/api/wallet/").status_code, 401)
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": other_session["refresh"]}, format="json").status_code, 401)
        # the tokens returned by the password change work
        self.assertEqual(self.bearer(response.data["access"]).get("/api/wallet/").status_code, 200)
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": response.data["refresh"]}, format="json").status_code, 200)
        self.login(password="N3w!Secure-Pass")

    def test_cannot_log_out_another_users_session(self):
        make_user("erin")
        dana = self.login()
        erin = self.login(username="erin")
        response = self.bearer(erin["access"]).post("/api/auth/logout/", {"refresh": dana["refresh"]}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": dana["refresh"]}, format="json").status_code, 200)

    def test_staff_only_endpoints_reject_regular_users(self):
        client = self.bearer(self.login()["access"])
        self.assertEqual(client.post("/api/contracts/deploy/").status_code, 403)
        self.assertEqual(client.post("/api/contracts/token/mint/", {"to": "0x" + "1" * 40, "amount": "1"}, format="json").status_code, 403)
