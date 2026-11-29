"""All REST endpoints, grouped by module. See docs/API.md."""
from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from accounts import views as accounts
from blockchain import views as blockchain
from explorer import views as explorer
from smartcontracts import views as contracts
from transactions import views as transactions
from wallet import views as wallet

from . import views

urlpatterns = [
    path("health/", views.HealthView.as_view()),
    path("dashboard/", views.DashboardView.as_view()),
    path("system/config/", blockchain.SystemConfigView.as_view()),
    # Authentication
    path("auth/register/", accounts.RegisterView.as_view()),
    path("auth/login/", accounts.LoginView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/logout/", accounts.LogoutView.as_view()),
    path("auth/me/", accounts.MeView.as_view()),
    path("auth/change-password/", accounts.ChangePasswordView.as_view()),
    # Wallet
    path("wallet/", wallet.MyWalletView.as_view()),
    path("wallet/activity/", wallet.WalletActivityView.as_view()),
    path("wallet/lookup/<str:address>/", wallet.WalletLookupView.as_view()),
    # Transactions (simulation ledger)
    path("transactions/", transactions.TransactionListCreateView.as_view()),
    path("transactions/preview/", transactions.TransactionPreviewView.as_view()),
    path("transactions/broadcast/", transactions.TransactionBroadcastView.as_view()),
    path("transactions/pending/", transactions.PendingPoolView.as_view()),
    path("transactions/<str:identifier>/", transactions.TransactionDetailView.as_view()),
    path("transactions/<str:identifier>/verify/", transactions.TransactionVerifyView.as_view()),
    # Mining & validation
    path("mining/status/", blockchain.MiningStatusView.as_view()),
    path("mining/mine/", blockchain.MineBlockView.as_view()),
    path("mining/jobs/<str:job_id>/", blockchain.MiningJobView.as_view()),
    path("mining/history/", blockchain.MiningHistoryView.as_view()),
    path("blockchain/validate/", blockchain.ValidateChainView.as_view()),
    path("blockchain/tamper-demo/", blockchain.TamperDemoView.as_view()),
    # Explorer
    path("explorer/blocks/", explorer.BlockListView.as_view()),
    path("explorer/blocks/<int:index>/", explorer.BlockDetailView.as_view()),
    path("explorer/chain/", explorer.ChainVisualView.as_view()),
    path("explorer/search/", explorer.SearchView.as_view()),
    path("explorer/stats/", explorer.NetworkStatsView.as_view()),
    # Smart contracts (Ethereum / Ganache)
    path("contracts/status/", contracts.ContractStatusView.as_view()),
    path("contracts/deploy/", contracts.DeployContractsView.as_view()),
    path("contracts/token/balance/<str:address>/", contracts.TokenBalanceView.as_view()),
    path("contracts/token/faucet/", contracts.FaucetView.as_view()),
    path("contracts/token/mint/", contracts.MintView.as_view()),
    path("contracts/token/unauthorized-mint-check/", contracts.UnauthorizedMintCheckView.as_view()),
    path("contracts/transactions/", contracts.ContractTransactionListView.as_view()),
    path("contracts/transactions/track/", contracts.TrackTransactionView.as_view()),
    path("contracts/transactions/<str:tx_hash>/", contracts.ContractTransactionDetailView.as_view()),
    path("contracts/registry/register/", contracts.RegistryRegisterView.as_view()),
    path("contracts/registry/update-status/", contracts.RegistryUpdateStatusView.as_view()),
    path("contracts/registry/verify/<str:identifier>/", contracts.RegistryVerifyView.as_view()),
    path("contracts/events/", contracts.EventListView.as_view()),
    path("contracts/events/sync/", contracts.EventSyncView.as_view()),
]
