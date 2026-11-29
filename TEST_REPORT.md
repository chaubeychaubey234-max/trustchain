# TrustChain audit: test report

Every result below comes from commands actually executed during this audit (24 November 2026). Nothing is estimated. Tests that could not run are listed in section 9 with the reason.

## 1. Environment
| Component | Version |
|---|---|
| OS | Linux x86_64 (cloud workspace) |
| Python | 3.13.18 (Django 5.2.19, DRF 3.18.3, SimpleJWT 5.5.1, web3 7.16.0, cryptography 50.0.2) |
| Node.js | 22.23.5 (Hardhat 2.29.2, OpenZeppelin 5.0.2, solc-js 0.8.24, Vite 5) |
| Ethereum node | Ganache 7.9.2 CLI, chain ID 1337, deterministic accounts, persistent database |
| Databases | SQLite 3 (default) and PostgreSQL 16.15 |
| Browser | Google Chrome (headless) driven by Playwright |

## 2. Baseline before any change
| Command | Result |
|---|---|
| `python manage.py check` | No issues |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate --check` | exit 0 |
| `python manage.py test` | **81 tests, OK** |
| `npm run compile` / `npm test` | Compiled and exported; **18 passing** |
| `npm run build` (frontend) | Built |

The baseline was green, yet the audit found 24 issues (BUG_REPORT.md). Most were in paths no test covered: concurrency under load, outages, sessions, Windows installation, MetaMask edge cases and corrupted data. The suite now covers those paths.

## 3. Final automated test results (after all fixes)
| Command | Result |
|---|---|
| `python manage.py check` | System check identified no issues (0 silenced) |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate --check` | exit 0 (dev database migrated after backup) |
| `python manage.py test` (SQLite) | **Ran 117 tests: OK (108 passed, 9 skipped = live suite)** |
| `python manage.py test smartcontracts.test_live_ganache` (live Ganache) | **Ran 9 tests: OK** |
| `python manage.py test` (PostgreSQL 16.15) | **Ran 117 tests: OK (108 passed, 9 skipped)** |
| live Ganache suite on PostgreSQL | **Ran 9 tests: OK** |
| `npm run compile` | Compiled; ABIs exported to `backend/smartcontracts/artifacts` |
| `npm test` (Hardhat) | **18 passing** |
| `npm run build` (frontend) | **Built successfully** (no errors) |

New tests added during the audit: **27 in the default suite** (81 → 108 passing) plus the **9-test live Ganache suite**.

## 4. Django test inventory

**accounts.tests.LoginTests** (4)

- login returns tokens and user: PASS
- protected routes require authentication: PASS
- superuser created from cli gets wallet on first login: PASS
- wrong password rejected: PASS

**accounts.tests.ProfileAndPasswordTests** (4)

- change password reencrypts wallet key: PASS
- invalid ethereum address rejected: PASS
- logout blacklists refresh token: PASS
- update profile: PASS

**accounts.tests.RegistrationTests** (3)

- duplicate username and email rejected: PASS
- registration creates user profile wallet and tokens: PASS
- weak or mismatched password rejected: PASS

**accounts.tests.SessionSecurityTests** (6)

- cannot log out another users session: PASS
- expired access token rejected: PASS
- password change ends all other sessions: PASS
- refresh rotation blacklists old refresh token: PASS
- staff only endpoints reject regular users: PASS
- tampered access token rejected: PASS

**blockchain.tests.CoreTests** (3)

- merkle root: PASS
- proof of work meets difficulty: PASS
- target and difficulty: PASS

**blockchain.tests.GenesisAndMiningTests** (7)

- block hash verification: PASS
- double spend rejected at mining time: PASS
- genesis block: PASS
- mining confirms pending transactions and updates balances: PASS
- mining creates linked block with valid pow: PASS
- mining reward issued: PASS
- tampered pending transaction is rejected at mining: PASS

**blockchain.tests.MiningInfrastructureTests** (3)

- database rejects inconsistent ledger rows: PASS
- failed job start releases the mining lock: PASS
- genesis exists right after migrate: PASS

**blockchain.tests.TamperDemoTests** (4)

- invalid requests: PASS
- nonce tampering breaks block hash: PASS
- remining moves the break to the next block: PASS
- tampering detected without touching database: PASS

**blockchain.tests.TamperMatrixTests** (6)

- balance overspend in history: PASS
- block field changes: PASS
- corrupted values are reported not crashing: PASS
- structural changes: PASS
- tamper api rejects non finite amounts: PASS
- transaction field changes: PASS

**blockchain.tests.ValidationTests** (5)

- clean chain is valid: PASS
- validation detects balance inconsistency: PASS
- validation detects broken link and pow: PASS
- validation detects modified transaction: PASS
- validation endpoint: PASS

**explorer.tests.ExplorerTests** (6)

- block detail includes transactions: PASS
- block list: PASS
- chain visual and stats: PASS
- dashboard endpoint: PASS
- out of range block numbers are not found: PASS
- search: PASS

**smartcontracts.tests.DeploymentTests** (5)

- contracts deployed and recorded: PASS
- disconnected node handled: PASS
- missing contract reports clear error: PASS
- status endpoint: PASS
- token metadata and supply: PASS

**smartcontracts.tests.MintingTests** (3)

- mint api restricted to staff: PASS
- unauthorized mint check endpoint: PASS
- unauthorized minting rejected by contract: PASS

**smartcontracts.tests.OperatorKeyAndConfigTests** (4)

- artifacts expose the expected interface: PASS
- backend signs locally with operator private key: PASS
- contracts configured by environment addresses: PASS
- invalid operator key is a clear configuration error: PASS

**smartcontracts.tests.RegistryRaceTests** (1)

- registration race reports duplicate not gateway error: PASS

**smartcontracts.tests.RegistryTests** (6)

- detail shows registry anchor: PASS
- duplicate registration rejected: PASS
- event sync stores contract events: PASS
- non participant cannot register: PASS
- register verify and update status: PASS
- unregistered transaction reports not existing: PASS

**smartcontracts.tests.TokenTests** (4)

- erc20 transfer via faucet confirmed by receipt: PASS
- failed transfer marked failed: PASS
- track rejects non mycoin transactions: PASS
- track user transfer reads receipt: PASS

**transactions.tests.PresignedBroadcastTests** (4)

- invalid signature rejected: PASS
- replayed transaction rejected: PASS
- signature from another key rejected: PASS
- valid presigned transaction accepted: PASS

**transactions.tests.PresignedValidationTests** (3)

- cannot broadcast from someone elses wallet: PASS
- nonce must be next in sequence: PASS
- stale timestamp rejected: PASS

**transactions.tests.TransferTests** (12)

- create signed transaction: PASS
- detail by id and hash: PASS
- digital signature verifies: PASS
- double spending prevented with pending transactions: PASS
- duplicate client reference rejected: PASS
- insufficient balance rejected: PASS
- invalid inputs rejected: PASS
- list and filter transactions: PASS
- nonces increase per sender: PASS
- preview does not create transaction: PASS
- tampered stored transaction fails verification: PASS
- wrong password cannot sign: PASS

**wallet.tests.CryptoTests** (3)

- encrypt decrypt round trip and wrong password: PASS
- key pair and address format: PASS
- sign and verify: PASS

**wallet.tests.WalletApiTests** (5)

- activity series: PASS
- balance reflects mining reward: PASS
- lookup receiver: PASS
- new wallet balance is zero: PASS
- wallet details never expose key material: PASS

**wallet.tests.WalletCreationTests** (3)

- each user gets a unique wallet: PASS
- private key is not stored in plaintext: PASS
- wrong password cannot unlock: PASS

**blockchain.tests.MiningApiTests** (1)

- mine endpoint runs real job: PASS

**blockchain.tests.MiningStatusOwnershipTests** (1)

- active job reports owner: PASS

**transactions.tests.ConcurrencyTests** (2)

- concurrent sends cannot overspend: PASS
- mining while users send keeps ledger consistent: PASS

**smartcontracts.test_live_ganache.LiveGanacheTests** (9): run against live Ganache 7.9.2 (skipped in the default run)

- connection chain id and supply: PASS
- hardhat deployed contracts via env: PASS
- node down is reported as unavailable: PASS
- operator private key signing: PASS
- pending until mined then confirmed: PASS
- registry register verify duplicate and events: PASS
- reverted transfer is marked failed: PASS
- unauthorized minting rejected: PASS
- wallet style transfer is confirmed by receipt: PASS

## 5. Solidity (Hardhat) test inventory
**MyCoin and TransactionRegistry**, 18 tests
- sets name, symbol and 18 decimals: PASS
- mints the initial supply to the owner and tracks total supply: PASS
- transfers tokens and emits Transfer: PASS
- updates both balances on transfer between users: PASS
- rejects transfers larger than the balance: PASS
- supports approve and transferFrom: PASS
- lets the owner mint and increases total supply: PASS
- rejects minting by non-owners: PASS
- blocks the previous owner from minting after ownership transfer: PASS
- grants admin and registrar roles to the deployer-provided admin: PASS
- stores a transaction record and emits TransactionRegistered: PASS
- prevents duplicate registration: PASS
- reports unknown transactions as not existing: PASS
- rejects writes from accounts without REGISTRAR_ROLE: PASS
- lets the admin grant REGISTRAR_ROLE to another account: PASS
- validates record fields: PASS
- moves Pending to Confirmed and then treats the status as final: PASS
- rejects status updates for unknown transactions or by outsiders: PASS

## 6. Load, database and installability tests

### 6.1 Concurrency stress (4 users sending continuously while 25 blocks are mined)
| Database | Before fix | After fix |
|---|---|---|
| SQLite | 22 completed, **3 failed: "database is locked"** (chain still valid) | **25 / 25 completed**, 0 server errors, chain valid (30 blocks, 80 transactions) |
| PostgreSQL 16 | not run before the fix | **25 / 25 completed**, 0 server errors, chain valid (30 blocks, 98 transactions) |

Concurrent sends (API, live server): 10 simultaneous 10-MYC transfers from a 50-MYC wallet gave **201 × 5 and 422 × 5**. Available balance ended at exactly 0, with no 500s.

### 6.2 Query counts (N+1 audit)
| Endpoint | Queries |
|---|---|
| `/api/transactions/` | 2 |
| `/api/transactions/pending/` | 1 |
| `/api/explorer/blocks/` | 3 |
| `/api/explorer/blocks/<n>/` | 5 |
| `/api/mining/history/` | 2 |
| `/api/contracts/transactions/` | 1 |
| `/api/blockchain/validate/` | 5 |
| `/api/explorer/stats/` | 11 before the fix, **8 after** |
| `/api/dashboard/` | 25 before the fix, **23 after** |

### 6.3 Windows installability (`pip download --only-binary=:all: --platform win_amd64`)
| Check | Before fix | After fix |
|---|---|---|
| `requirements.txt`, Python 3.11–3.14 | all wheels available | all wheels available |
| `requirements-dev.txt`, Python 3.11–3.14 | **fails: `safe-pysha3` has no wheels (needs a C compiler)** | all wheels available |
| Python 3.10 (both files) | not checked before the fix | all wheels available |
| Clean wheel-only venv, full test suite | n/a | **117 tests OK (9 live skipped)**, `safe-pysha3` not installed |
| npm lock files: Windows native packages | `@nomicfoundation/edr-win32-x64-msvc`, `@esbuild/win32-x64`, `@rollup/rollup-win32-x64-msvc` present | same |

### 6.4 Ganache
- `npm run ganache` creates `.ganache-db` on first start. Contracts and registry records survived a stop and restart (verified twice).
- On Node 22, Ganache prints a harmless `uws_…node` fallback message (documented in the README).

## 7. End-to-end workflow (fresh database, live Django + Ganache + Chrome)
Final run settings: a new SQLite database, `MINING_DIFFICULTY=23` (long enough to watch another user's mining job) and `TOKEN_FAUCET_COOLDOWN_SECONDS=5` (so consecutive test steps don't block each other). The 5-minute default cooldown is covered by the unit test `test_erc20_transfer_via_faucet_confirmed_by_receipt` (429 on a repeat request).

### 7.1 The 23 required steps
Steps 1–16 and 20–23 ran through the REST API; steps 17–19 ran in the browser.

| Step | Result | Detail |
|---|---|---|
| 1. Register asha | PASS | HTTP 201 |
| 1. Register ravi | PASS | HTTP 201 |
| 2. Wallet generated for asha | PASS | MYCcddaf9d1f54 |
| 2. Wallet generated for ravi | PASS | MYC38a8d70c1e5 |
| 3. Login as first user | PASS |  |
| 4. Mine a block | PASS | block #1 nonce 7978618 7978619 hashes 4.334s |
| 5. Mining reward credited | PASS | 50.00000000 |
| 6. Send MyCoin to second user | PASS | tx 24a55458e1e4 preview after=37.50000000 |
| 7. Digital signature verifies | PASS | ECDSA secp256k1 / SHA-256 |
| 8. Mine another block | PASS | included 1 |
| 9. Both balances correct | PASS | asha 37.50000000, ravi 62.50000000 |
| 10. Transaction visible in explorer | PASS | search by hash + id, listed in block #2 |
| 11. Full chain validation | PASS | 3 blocks 3 txs |
| 12. Isolated tamper demonstration | PASS | invalid block #2: Recalculated block hash does not match the stored hash. |
| 13. Original database unchanged | PASS | re-mine attack moved break to block #2 |
| 14. Ganache connected | PASS | Ganache/v7.9.2/EthereumJS TestRPC/v7.9.2/ethereum-js |
| 15. Deploy both Solidity contracts (Django Web3.py) | PASS | MyCoin 0xbCFC9461; TransactionRegistry 0x9A6448b4 |
| 16. MyCoin token supply verified | PASS | 1000000 |
| 20. Register a ledger transaction on TransactionRegistry | PASS | eth tx 0xe27092081a block 133 gas 322539 |
| 21. On-chain record verified against ledger | PASS | amount 12.50000000 status confirmed |
| 22. Contract events synchronized | PASS | stored 5 up to block 133: ['OwnershipTransferred', 'RoleGranted', 'TransactionRegistered', 'Transfer'] |
| 23a. Ledger states: pending -> confirmed, tampered pending -> failed | PASS | failure reason: Transaction hash mismatch (data was altered after signing). |
| 23b. Ethereum states: pending until receipt -> confirmed; reverted -> failed | PASS | pending->confirmed (block 135), revert->failed |
| 17. Connect MetaMask (address, network ID, ETH and MYC balance shown) | PASS | Ethereum address 0xffcf8f…c409f0 Network ID 1337 ETH balance (gas) 1,000 ETH MYC token balance 198 MYC |
| 18. Request test tokens (confirmed only after receipt) | PASS | Confirmed by receipt in block 139 (gas used 34,510). Transaction hash: 0xe8ab9802cbf6…55ca544541 |
| 19. Transfer ERC-20 tokens via MetaMask | PASS | 1 -> 3.5 MYC |

### 7.2 Browser workflow (all 17 pages, MetaMask, responsiveness)
MetaMask cannot run as an extension in a headless browser. Its role was played by an EIP-1193 provider injected into the page. It forwards every JSON-RPC call to Ganache's unlocked accounts, and it can simulate a user rejection, an account switch and permission revocation. The app's real ethers.js code ran unchanged.

| Check | Result | Detail |
|---|---|---|
| UI: protected page redirects to login when signed out | PASS |  |
| UI: login returns to the page originally requested | PASS |  |
| UI: page / renders | PASS |  |
| UI: page /dashboard renders | PASS |  |
| UI: page /wallet renders | PASS |  |
| UI: page /send renders | PASS |  |
| UI: page /receive renders | PASS |  |
| UI: page /transactions renders | PASS |  |
| UI: page /transactions/57d37274-daa9-4266-9cef-5e4e7d6cfc6a renders | PASS |  |
| UI: page /mining renders | PASS |  |
| UI: page /explorer renders | PASS |  |
| UI: page /explorer/blocks/2 renders | PASS |  |
| UI: page /validation renders | PASS |  |
| UI: page /contracts renders | PASS |  |
| UI: page /contracts/history renders | PASS |  |
| UI: page /profile renders | PASS |  |
| UI: page /settings renders | PASS |  |
| UI: page /login renders (signed out) | PASS |  |
| UI: page /register renders (signed out) | PASS |  |
| UI: dashboard balance matches API | PASS | api 138.50000000 |
| UI: transaction pagination works | PASS |  |
| UI: header search finds blocks and transactions | PASS |  |
| MetaMask: rejected request handled (nothing sent) | PASS |  |
| MetaMask: pending transaction detected, then confirmed by receipt | PASS |  |
| MetaMask: account switch updates UI and linked address | PASS | 0xd03ea8624c8c5987235048901fb614fdca89b117 |
| MetaMask: insufficient gas / tokens handled before sending | PASS |  |
| MetaMask: disconnect persists after reload | PASS |  |
| UI: another user's mining job shows 'Another miner is busy' (not a failure) | PASS |  |
| UI: mobile layout has no horizontal overflow | PASS | overflow 0px |

Summary: **32 / 32 browser checks passed**, counting steps 17–19 (listed in 7.1) and the 29 checks above. No runtime page errors.

### 7.3 Failure cases (invalid input, insufficient balance, unauthorized users, duplicates, network failure)
The network-failure checks stopped the real Ganache process and then restarted it.

| Check | Result | Detail |
|---|---|---|
| Invalid registration inputs -> 400 | PASS |  |
| Invalid transfer inputs -> 400 | PASS | [400, 400, 400, 400, 400, 400, 400, 400] |
| Validation errors are meaningful | PASS | Amount must be a number. |
| Invalid tamper/search/faucet/track inputs -> 400 | PASS |  |
| Insufficient balance -> 422 with available balance | PASS |  |
| Wrong signing password -> 403 (key not unlocked) | PASS |  |
| No token -> 401 on protected endpoints | PASS | [401, 401, 401, 401, 401, 401, 401, 401] |
| Forged token -> 401 | PASS |  |
| Regular user cannot deploy or mint -> 403 | PASS |  |
| Non-participant cannot anchor someone else's transaction -> 403 | PASS |  |
| Cannot log out another user's session -> 403 | PASS |  |
| Cannot broadcast from another user's wallet -> 400 | PASS |  |
| Duplicate client reference -> 409 pointing at the original | PASS |  |
| Duplicate on-chain registration -> 409 | PASS |  |
| Concurrent mining request -> 409 (one miner at a time) | PASS | A block is already being mined. Wait for it to finish. |
| Ganache stopped: status reports disconnected, contract calls -> 503 with guidance | PASS | [503, 503, 503, 503]; Cannot reach the Ethereum node at http://127.0.0.1:8545. Start Ganache |
| Ganache stopped: simulation ledger keeps working | PASS |  |
| Ganache restarted: contracts and registry records persisted | PASS | registry records 1 |

### 7.4 Session and outage handling in the browser
These checks stopped and restarted the real Django process.

| Check | Result | Detail |
|---|---|---|
| UI: API outage shows a retry screen and keeps the session | PASS |  |
| UI: Retry restores the dashboard without logging in again | PASS |  |
| UI: password change elsewhere ends this session (redirect + message) | PASS |  |
| UI: user can log in with the new password (returns to the requested page) | PASS |  |

## 8. Results before the fixes (reproductions)
| Reproduction | Observed before the fix | After the fix |
|---|---|---|
| Tamper demo `value=NaN` | HTTP 500 | 400 |
| Refresh another session after a password change | 200 (still valid) | 401 |
| User B logs out user A's refresh token | 205, A's session ended | 403 |
| Mining while 4 users send (SQLite) | 3 / 25 jobs failed | 25 / 25 |
| `ETH_OPERATOR_PRIVATE_KEY=0x1234 deploy_contracts` | Python traceback | clear configuration error (503 via API) |
| Phone layout (390 px) | 268 px horizontal overflow | 0 px on 13 pages |
| Django stopped, page reloaded | Dashboard TypeError, then redirect to login | retry screen, session kept |
| Another user mining | false "failed" (403 polling), then a stuck spinner | "Another miner is busy", unlocks when done |
| Windows test dependencies | `safe-pysha3` needs a C compiler | wheels only |

## 9. Not executed, or verified only partly
| Item | Status |
|---|---|
| Real MetaMask browser extension | **Not executed.** Headless Chrome can't load extensions. The flow was verified with an EIP-1193 stand-in that forwards to Ganache, so the app code, contract calls and receipts are real, but MetaMask's own prompts (add network, watch asset, signature UI) were not shown. |
| Running on Windows / PowerShell | **Not executed.** Windows wheel and npm native-package availability was verified (6.3), but the commands were not run on Windows. |
| Ganache desktop app (port 7545) | **Not executed.** The CLI was used. |
| Node.js 18 / 20 | **Not executed.** Node 22 was used. |
| TC-12 "untracked" transfer notice | Code review and build only. |
| TC-21 rate-limit values (`heavy` 60/min) | Configuration review only; throttling is disabled during tests. |
| Load beyond the stress test above | Not executed. |
