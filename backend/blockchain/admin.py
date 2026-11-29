from django.contrib import admin

from .models import Block, MiningReward


@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ("index", "hash", "miner", "tx_count", "difficulty", "timestamp")
    search_fields = ("hash",)
    readonly_fields = [f.name for f in Block._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MiningReward)
class MiningRewardAdmin(admin.ModelAdmin):
    list_display = ("block", "wallet", "amount", "created_at")
    readonly_fields = ("block", "wallet", "transaction", "amount", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
