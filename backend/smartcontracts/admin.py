from django.contrib import admin

from .models import BlockchainEvent, ContractTransaction, SmartContract


@admin.register(SmartContract)
class SmartContractAdmin(admin.ModelAdmin):
    list_display = ("name", "address", "chain_id", "source", "is_active", "deployed_at")
    list_filter = ("name", "is_active", "chain_id")


@admin.register(ContractTransaction)
class ContractTransactionAdmin(admin.ModelAdmin):
    list_display = ("tx_hash", "function", "origin", "status", "block_number", "created_at")
    list_filter = ("status", "function", "origin")
    search_fields = ("tx_hash", "from_address", "to_address")


@admin.register(BlockchainEvent)
class BlockchainEventAdmin(admin.ModelAdmin):
    list_display = ("event_name", "contract", "block_number", "tx_hash", "log_index")
    list_filter = ("event_name",)
