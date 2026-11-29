from django.contrib import admin

from .models import Wallet


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ("address", "user", "balance", "next_nonce", "created_at")
    search_fields = ("address", "user__username")
    # Encrypted key material is never shown, even to administrators.
    exclude = ("encrypted_private_key", "key_salt", "key_nonce")
    readonly_fields = ("address", "public_key", "balance", "next_nonce", "kdf_n", "kdf_r", "kdf_p")

    def has_add_permission(self, request):
        return False  # wallets are created from the user's password at registration/login
