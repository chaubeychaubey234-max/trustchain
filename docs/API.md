# TrustChain REST API

Base URL: `http://127.0.0.1:8000/api`. During development the React app calls it as `/api` through the Vite proxy.

**Authentication.** Send `Authorization: Bearer <access token>` on every endpoint except register, login, refresh and health. Access tokens last 30 minutes. Exchange the refresh token at `/auth/refresh/`.

**Errors.** Every error response has the same shape:

```json
{ "detail": "Insufficient balance for this transaction.", "code": "insufficient_balance", "errors": { "available_balance": "37.50000000" } }
```

| Status | Meaning |
|---|---|
| 400 | Invalid input (`invalid_input`, `validation_failed`, `invalid_signature`) |
| 401 | Missing or expired token |
| 403 | Not allowed (`permission_denied`, `wallet_unlock_failed`) |
| 404 | Not found |
| 409 | Conflict (`duplicate_transaction`, `mining_in_progress`, `chain_conflict`) |
| 422 | `insufficient_balance` |
| 429 | Rate limited (login, faucet, and the CPU-heavy validate / tamper-demo endpoints at 60/min) |
| 502 / 503 | Ethereum node or contract problem (`contract_call_failed`, `ethereum_unavailable`, `contract_not_configured`) |

**Pagination.** List endpoints return `{count, page, pages, next, previous, results}`. They accept `?page=` and `?page_size=` (max 100).

---

## Authentication and profile

| Method | Path | Body / query | Notes |
|---|---|---|---|
| POST | `/auth/register/` | `username, email, password, confirm_password, display_name?` | 201 → `{user, access, refresh}`. Creates profile + wallet |
| POST | `/auth/login/` | `username, password` | → `{user, access, refresh}` |
| POST | `/auth/refresh/` | `refresh` | → `{access, refresh}` (rotated) |
| POST | `/auth/logout/` | `refresh` | 205. Blacklists the refresh token. 403 if the token belongs to another user |
| GET | `/auth/me/` | | Current user + profile |
| PATCH | `/auth/me/` | `email?, profile: {display_name?, bio?, ethereum_address?, auto_refresh?, compact_hashes?}` | |
| POST | `/auth/change-password/` | `old_password, new_password` | Re-encrypts the wallet key, ends every existing session (old tokens → 401 `session_revoked`) and returns a new token pair |

## Wallet (simulation ledger)

| Method | Path | Notes |
|---|---|---|
| GET | `/wallet/` | Address, public key, confirmed / available / pending balances, counts, next nonce. Never key material |
| GET | `/wallet/activity/?days=14` | Daily confirmed sent / received / mined totals |
| GET | `/wallet/lookup/<address>/` | Checks that a receiver exists → `{address, username, display_name, is_self}` |

## Transactions

| Method | Path | Body / query | Notes |
|---|---|---|---|
| GET | `/transactions/` | `direction=sent\|received\|mined`, `status=pending\|confirmed\|failed`, `search=` | Your transactions |
| POST | `/transactions/preview/` | `receiver_address, amount, note?` | Review data, no signing |
| POST | `/transactions/` | `receiver_address, amount, note?, password, client_reference?` | 201. Signs with your key and adds to the pending pool |
| POST | `/transactions/broadcast/` | `sender_address, receiver_address, amount, note, nonce, timestamp, signature, client_reference?` | Submit a transaction signed outside the server |
| GET | `/transactions/pending/` | | The mempool |
| GET | `/transactions/<tx_id or tx_hash>/` | | Details + `verification` + `registry_anchor` |
| GET | `/transactions/<tx_id or tx_hash>/verify/` | | Recomputed hash and signature check |

Example: send

```http
POST /api/transactions/
{ "receiver_address": "MYCe42b22fb6d5...29d1217af1", "amount": "12.5", "note": "books",
  "password": "********", "client_reference": "4a0c2b0e-8c1f-4f7e-9c60-0f2a7f7f0d11" }
```

```json
{ "tx_id": "f18c1bf4-...", "tx_hash": "521bac03...", "status": "pending", "amount": "12.50000000",
  "sender_address": "MYC639c...", "receiver_address": "MYCe42b...", "nonce": 0,
  "signature": "3044022...", "block_index": null, "direction": "sent" }
```

Signed payload (canonical JSON, sorted keys, no spaces). `tx_hash = SHA-256(payload)`; the signature is ECDSA secp256k1 / SHA-256 over the same bytes:

```json
{"amount":"12.50000000","chain":"trustchain-sim-1","kind":"transfer","nonce":0,"note":"books",
 "receiver":"MYCe42b...","sender":"MYC639c...","timestamp":"2026-11-24T06:54:55.123456Z"}
```

## Mining and validation

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/mining/status/` | | Difficulty (bits), target, expected attempts, height, pending pool, rewards, latest block, active job (`is_mine` says whether you started it) |
| POST | `/mining/mine/` | | 202 → job. 409 if a block is already being mined |
| GET | `/mining/jobs/<id>/` | | `{status, current_nonce, last_hash, hash_rate, elapsed, result, error}`. Poll it |
| GET | `/mining/history/?scope=mine` | | Mined blocks and rewards |
| GET | `/blockchain/validate/` | | Full integrity report: `checks[]`, `errors[]`, `first_invalid_block` |
| GET | `/blockchain/tamper-demo/` | | Blocks and transactions you can tamper with |
| POST | `/blockchain/tamper-demo/` | `block_index, field (amount\|receiver\|note\|nonce), value, tx_position?, remine?` | Runs on an isolated copy → `chain_status, invalid_block, validation_error, expected_hash, actual_hash, chain[]` |
| GET | `/system/config/` | | Chain parameters |

## Explorer

| Method | Path | Notes |
|---|---|---|
| GET | `/explorer/blocks/` | Paginated, newest first |
| GET | `/explorer/blocks/<index>/` | Header, transactions, neighbours, confirmations |
| GET | `/explorer/chain/?limit=8` | Recent blocks with hash links |
| GET | `/explorer/search/?q=` | Block number, block hash, tx hash, tx ID or `MYC` address → `{type, ...}` |
| GET | `/explorer/stats/` | Height, supply, counts, averages |
| GET | `/dashboard/` | Everything the dashboard shows, in one call |
| GET | `/health/` | Public liveness check |

## Smart contracts (Ethereum / Ganache)

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/contracts/status/` | | Node connection, chain ID, contracts, token supply, registry count, linked-address balance |
| POST | `/contracts/deploy/` | | Admin only. Deploys both contracts with Web3.py |
| GET | `/contracts/token/balance/<0x address>/` | | ERC-20 `balanceOf` |
| POST | `/contracts/token/faucet/` | `address` | Sends `TOKEN_FAUCET_AMOUNT` MYC from the operator. One per address per cooldown |
| POST | `/contracts/token/mint/` | `to, amount` | Admin only. Owner mint |
| POST | `/contracts/token/unauthorized-mint-check/` | `from_address?` | Dry-run `mint()` as a non-owner → decoded revert |
| POST | `/contracts/transactions/track/` | `tx_hash` | Track a MetaMask transaction; the status comes from the receipt |
| GET | `/contracts/transactions/` | `scope=mine`, `contract=MyCoin\|TransactionRegistry`, `status=`, `related=<ledger tx hash>` | History |
| GET | `/contracts/transactions/<tx_hash>/` | | Re-checks the receipt while pending |
| POST | `/contracts/registry/register/` | `tx_id` or `tx_hash` | Anchor a ledger transaction (sender, receiver or admin) |
| POST | `/contracts/registry/update-status/` | `tx_id` or `tx_hash` | Pending → Confirmed / Failed on-chain |
| GET | `/contracts/registry/verify/<tx_id or tx_hash>/` | | On-chain record compared field by field with the ledger |
| GET | `/contracts/events/?contract=` | | Stored contract events |
| POST | `/contracts/events/sync/` | | Fetch new logs from the node |

## Management commands

| Command | Purpose |
|---|---|
| `python manage.py deploy_contracts [--supply N]` | Deploy MyCoin + TransactionRegistry with Web3.py |
| `python manage.py listen_events [--interval 3] [--once]` | Poll and store contract events |
| `python manage.py mine_block <username>` | Mine one block from the command line |
| `python manage.py validate_chain` | Print the integrity report |
