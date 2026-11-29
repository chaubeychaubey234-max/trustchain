from django.apps import AppConfig
from django.db.models.signals import post_migrate


def create_genesis(sender, using="default", verbosity=1, **kwargs):
    from django.db import DatabaseError

    from .models import Block
    from .services import ensure_genesis

    try:
        if Block.objects.using(using).filter(index=0).exists():
            return
        block = ensure_genesis()
    except DatabaseError:
        return  # tables not ready (partial migration); the genesis block is still created lazily on first use
    if verbosity >= 1:
        print(f"  Mined genesis block {block.hash[:16]}... (difficulty {block.difficulty})")


class BlockchainConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "blockchain"

    def ready(self):
        post_migrate.connect(create_genesis, sender=self, dispatch_uid="trustchain_create_genesis")
