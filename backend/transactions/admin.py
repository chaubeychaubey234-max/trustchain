from django.contrib import admin

from .models import Transaction


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("tx_hash", "kind", "status", "amount", "sender", "receiver", "block", "timestamp")
    list_filter = ("status", "kind")
    search_fields = ("tx_hash", "tx_id", "sender__address", "receiver__address")
    readonly_fields = [f.name for f in Transaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
