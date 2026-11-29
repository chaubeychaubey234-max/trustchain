"""Domain errors shared by all TrustChain apps.

Services raise these plain exceptions; api.exceptions maps them to HTTP
responses so business logic stays independent of Django REST Framework.
"""


class DomainError(Exception):
    status_code = 400
    code = "domain_error"

    def __init__(self, message, *, details=None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationFailed(DomainError):
    code = "validation_failed"


class NotFound(DomainError):
    status_code = 404
    code = "not_found"


class PermissionDenied(DomainError):
    status_code = 403
    code = "permission_denied"


class WalletLocked(DomainError):
    """The supplied password could not decrypt the wallet's private key."""

    status_code = 403
    code = "wallet_unlock_failed"


class InsufficientBalance(DomainError):
    status_code = 422
    code = "insufficient_balance"


class InvalidSignature(DomainError):
    code = "invalid_signature"


class DuplicateTransaction(DomainError):
    status_code = 409
    code = "duplicate_transaction"


class MiningInProgress(DomainError):
    status_code = 409
    code = "mining_in_progress"


class ChainConflict(DomainError):
    status_code = 409
    code = "chain_conflict"


class BlockchainUnavailable(DomainError):
    status_code = 503
    code = "ethereum_unavailable"


class ContractNotConfigured(DomainError):
    status_code = 503
    code = "contract_not_configured"


class ContractCallFailed(DomainError):
    status_code = 502
    code = "contract_call_failed"


class RateLimited(DomainError):
    status_code = 429
    code = "rate_limited"
