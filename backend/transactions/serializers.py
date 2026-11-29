from rest_framework import serializers

from .models import Transaction


class TransactionSerializer(serializers.ModelSerializer):
    sender_address = serializers.CharField(read_only=True)
    receiver_address = serializers.CharField(read_only=True)
    sender_username = serializers.SerializerMethodField()
    receiver_username = serializers.SerializerMethodField()
    block_index = serializers.IntegerField(source="block.index", read_only=True, default=None)
    block_hash = serializers.CharField(source="block.hash", read_only=True, default=None)
    direction = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "tx_id",
            "tx_hash",
            "kind",
            "status",
            "sender_address",
            "receiver_address",
            "sender_username",
            "receiver_username",
            "amount",
            "note",
            "nonce",
            "timestamp",
            "signature",
            "failure_reason",
            "block_index",
            "block_hash",
            "position",
            "direction",
            "created_at",
            "confirmed_at",
        ]

    def get_sender_username(self, tx):
        return tx.sender.user.username if tx.sender_id else None

    def get_receiver_username(self, tx):
        return tx.receiver.user.username

    def get_direction(self, tx):
        wallet = self.context.get("wallet")
        if not wallet:
            return None
        if tx.kind == Transaction.Kind.REWARD and tx.receiver_id == wallet.pk:
            return "mined"
        if tx.sender_id == wallet.pk:
            return "sent"
        if tx.receiver_id == wallet.pk:
            return "received"
        return None


class SendSerializer(serializers.Serializer):
    receiver_address = serializers.CharField(max_length=64)
    amount = serializers.CharField(max_length=40)
    note = serializers.CharField(max_length=140, required=False, allow_blank=True, default="")
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    client_reference = serializers.UUIDField(required=False, allow_null=True)


class PreviewSerializer(serializers.Serializer):
    receiver_address = serializers.CharField(max_length=64)
    amount = serializers.CharField(max_length=40)
    note = serializers.CharField(max_length=140, required=False, allow_blank=True, default="")


class BroadcastSerializer(serializers.Serializer):
    sender_address = serializers.CharField(max_length=64)
    receiver_address = serializers.CharField(max_length=64)
    amount = serializers.CharField(max_length=40)
    note = serializers.CharField(max_length=140, required=False, allow_blank=True, default="")
    nonce = serializers.IntegerField(min_value=0)
    timestamp = serializers.CharField(max_length=40)
    signature = serializers.RegexField(r"^[0-9a-fA-F]{16,200}$")
    client_reference = serializers.UUIDField(required=False, allow_null=True)
