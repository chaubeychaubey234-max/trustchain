# TrustChain audit: bug report

Audit date: 24 November 2026. The audit worked on the existing codebase. It kept the architecture, features and UI design, and rebuilt nothing.

Every issue below was either reproduced before fixing (live request, failing test or stress run) or found by code inspection and then confirmed with a new test. "Verification" lists what was actually executed after the fix. TEST_REPORT.md has the complete test inventory and results.

**Severity scale:** High = wrong results, data or session risk, or blocks installation. Medium = incorrect behaviour in a supported flow. Low = robustness, accessibility, documentation or defence-in-depth.

| ID | Severity | Module | Summary | Status |
|---|---|---|---|---|
| TC-01 | High | Blockchain validation | Validator crashed (HTTP 500) on non-numeric amounts; tamper demo accepted `NaN` | Fixed |
| TC-02 | High | Authentication | Changing the password did not end other sessions | Fixed |
| TC-03 | Medium | Authentication | Logout could revoke another user's refresh token | Fixed |
| TC-04 | Medium | Mining API + UI | Another user's mining job showed as a failure, then (after the first fix) as a stuck spinner | Fixed |
| TC-05 | Medium | Mining | Global mining lock leaked if job start failed: all mining blocked until restart | Fixed |
| TC-06 | High | Database concurrency | "database is locked" mining failures on SQLite under concurrent sends | Fixed |
| TC-07 | Medium | Web3.py | Invalid `ETH_OPERATOR_PRIVATE_KEY` crashed with a raw traceback / HTTP 500 | Fixed |
| TC-08 | Medium | Web3.py / registry | Concurrent duplicate anchoring returned 502 instead of 409 | Fixed |
| TC-09 | Medium | MetaMask | ETH (gas) balance not displayed | Fixed |
| TC-10 | Medium | MetaMask | Insufficient gas, insufficient tokens and contract reverts showed raw ethers errors | Fixed |
| TC-11 | Low | MetaMask | Account switch did not relink the profile; Disconnect did not survive a reload | Fixed |
| TC-12 | Medium | MetaMask | Transaction hash lost if the backend could not record a broadcast transfer | Fixed |
| TC-13 | High | Frontend session | API outage at page load logged the user out | Fixed |
| TC-14 | High | Frontend error handling | Empty-body 5xx produced an empty error message; Dashboard crashed (TypeError) | Fixed |
| TC-15 | Low | Frontend HTML / a11y | 11 buttons nested in links, dead `#` links, mouse-only table rows | Fixed |
| TC-16 | Medium | Responsive layout | 268 px horizontal overflow on phones; tamper results overflowed on desktop | Fixed |
| TC-17 | Low | Admin / ledger integrity | Admin could add or delete ledger records; adding a wallet crashed | Fixed |
| TC-18 | Low | Database integrity | No database-level enforcement of core ledger invariants | Fixed |
| TC-19 | Low | Performance | Redundant count queries in network statistics | Fixed |
| TC-20 | Low | UX / startup | Genesis block mined inside the first user request (seconds of blocking) | Fixed |
| TC-21 | Low | Security (DoS) | CPU-heavy endpoints (validation, tamper re-mine) were not rate limited | Fixed |
| TC-22 | High | Installation (Windows) | `requirements-dev.txt` needed a C compiler on Windows | Fixed |
| TC-23 | Low | Explorer | Out-of-range block numbers reached the database | Fixed |
| TC-24 | Low | Documentation | Alarming Ganache message on Node 22; Python range outdated | Fixed |

---

## TC-01: Validator crashed on corrupted amounts; tamper demo accepted NaN
- **Severity:** High
- **Module:** `blockchain/core.py`, `blockchain/services.py`
- **Description:** `POST /api/blockchain/tamper-demo/` with `value: "NaN"` returned HTTP 500. More broadly, any corrupted, non-numeric amount or timestamp in the data being validated crashed the integrity checker instead of being reported as tampering.
- **Root cause:**
  - `Decimal("NaN") <= 0` raises `InvalidOperation` instead of returning False.
  - `format_amount` passed NaN through unchanged.
  - Payload hashing and timestamp parsing had no error handling.

  The integrity checker failed exactly when the data was most corrupted.
- **Fix:**
  - Added `_parse_amount` and `_parse_time` helpers. Malformed transactions are now reported as `transaction_hash` / `block_order` failures, and the remaining checks continue.
  - The tamper demo now accepts only finite numbers below 10^12.
- **Verification:**
  - Repro before the fix: HTTP 500. After the fix: `NaN`, `Infinity`, `-Infinity`, `1e400` and `abc` all return 400.
  - New tests: `TamperMatrixTests.test_corrupted_values_are_reported_not_crashing` and `test_tamper_api_rejects_non_finite_amounts` pass.

## TC-02: Password change did not end other sessions
- **Severity:** High
- **Module:** `accounts/` (`models.py`, new `authentication.py`, `services.py`, `views.py`, `serializers.py`), `trustchain/settings.py`, migration `accounts/0002_user_session_version`
- **Description:** After a password change, refresh and access tokens issued to other devices kept working. Repro: two logins → change the password in one → refreshing with the other returned **200**.
- **Root cause:** JWTs are stateless. `change_password` re-encrypted the wallet key and set the new password, but never invalidated any token.
- **Fix:**
  - Added a `User.session_version` counter. Every token carries it as the `sv` claim. A password change increments the counter, and a custom `TrustChainJWTAuthentication` rejects tokens whose `sv` doesn't match.
  - All outstanding refresh tokens are blacklisted, and the response carries a fresh token pair.
  - A first attempt used a timestamp cutoff. Its own test failed because JWT `iat` has whole-second resolution: tokens issued in the same second slipped through. That approach was replaced by the version counter.
- **Verification:**
  - `SessionSecurityTests.test_password_change_ends_all_other_sessions`: old access and refresh tokens for both sessions → 401, new tokens → 200, login with the new password works.
  - Browser E2E: changing the password elsewhere ends the session with a "Your session ended" message.

## TC-03: Logout accepted another user's refresh token
- **Severity:** Medium
- **Module:** `accounts/views.py`
- **Description:** `POST /api/auth/logout/` blacklisted whatever refresh token it was given. Repro: user B logged out user A's token (205), which ended A's session.
- **Root cause:** No ownership check on the token's `user_id` claim.
- **Fix:** Return 403 unless the token belongs to the authenticated caller.
- **Verification:** `test_cannot_log_out_another_users_session`; failure battery "Cannot log out another user's session → 403".

## TC-04: Another user's mining job shown as failed, then stuck
- **Severity:** Medium
- **Module:** `blockchain/views.py`, `frontend/src/pages/Mining.jsx`
- **Description:** While user A was mining, user B's Mining page polled A's job, got 403 and showed "failed". During the audit, the first frontend fix still seeded the console's state from A's job. That showed a permanent "Mining…" spinner, which the browser E2E run caught.
- **Root cause:** `/api/mining/status/` didn't say whose job was active. The page treated any active job as its own (polling it, and initialising its state from it).
- **Fix:**
  - `active_job.is_mine` is now included in the status response.
  - The page resumes and polls only its own job. Otherwise it shows "Another miner is busy" with the miner's address, and the button unlocks when the job finishes.
  - A 409 from a mining request no longer starts polling a foreign job.
- **Verification:**
  - `MiningStatusOwnershipTests`.
  - Browser E2E: "another user's mining job shows 'Another miner is busy'" and "mine button unlocks when the other miner finishes" both pass.

## TC-05: Mining lock leaked after a failed start
- **Severity:** Medium
- **Module:** `blockchain/jobs.py`
- **Description:** `start_job` acquired the process-wide mining lock, then ran genesis creation and started the worker thread. If either raised, the lock was never released, and every later mining request returned 409 until the server restarted.
- **Root cause:** The lock was released only by the worker thread's `finally`.
- **Fix:** Release the lock if anything fails before the thread starts.
- **Verification:** `test_failed_job_start_releases_the_mining_lock`. A failure is injected only into `ensure_genesis`; mining logic itself is not mocked.

## TC-06: "database is locked" on SQLite under concurrent load
- **Severity:** High
- **Module:** `trustchain/settings.py`
- **Description:** Stress test: 25 mining jobs while 4 users sent transfers continuously. **3 of 25 mining jobs failed** with "database is locked". The chain stayed valid, because atomic commits rolled back, but the blocks were lost.
- **Root cause:** SQLite's default deferred transactions. The block commit reads the chain tip first and writes later. When a sender already holds the write lock, SQLite refuses the read-to-write lock upgrade immediately (to avoid deadlock) instead of waiting for the busy timeout.
- **Fix:**
  - `OPTIONS["transaction_mode"] = "IMMEDIATE"` (Django ≥ 5.1): each transaction takes the write lock up front and waits for its turn.
  - The test database is now a file. Django's default in-memory shared-cache database uses table locks that fail instantly, so concurrency tests on it don't reflect the real `db.sqlite3`.
- **Verification:**
  - After the fix: **25 of 25** mining jobs completed on SQLite and 25 of 25 on PostgreSQL 16, with 0 server errors and a valid chain.
  - `ConcurrencyTests`: 10 simultaneous 10-MYC sends from a 50-MYC wallet give exactly 5 × 201 and 5 × 422, with nonces 0–4.
  - The mining-while-sending test shows no errors, a valid chain, and total balances equal to total rewards.

## TC-07: Invalid operator private key crashed the backend
- **Severity:** Medium
- **Module:** `smartcontracts/web3_client.py`
- **Description:** `ETH_OPERATOR_PRIVATE_KEY=0x1234 python manage.py deploy_contracts` printed a raw `ValueError` traceback. The faucet and other API calls returned 500.
- **Root cause:** `Account.from_key` errors were not handled.
- **Fix:** Raise `ContractNotConfigured` (HTTP 503) with instructions to paste a 64-hex key from Ganache or leave the variable empty.
- **Verification:** `test_invalid_operator_key_is_a_clear_configuration_error` (command, API 503 and status page message).

## TC-08: Concurrent duplicate anchoring returned 502
- **Severity:** Medium
- **Module:** `smartcontracts/services.py`
- **Description:** If two requests anchored the same ledger transaction at once, both passed the `exists()` pre-check. The second then reverted on-chain with `DuplicateTransaction`, and the API reported 502 "contract call failed".
- **Root cause:** A check-then-act race. The on-chain revert wasn't mapped to the domain error.
- **Fix:** A `DuplicateTransaction` revert is now reported as 409, like the pre-check. The contract itself already prevented the duplicate.
- **Verification:** `RegistryRaceTests` makes the pre-check stale and lets the real on-chain revert happen. Live failure battery: duplicate registration → 409.

## TC-09: ETH balance missing in MetaMask panel
- **Severity:** Medium
- **Module:** `frontend/src/lib/eth.js`, `pages/Contracts.jsx`
- **Description:** The audit requires the ETH balance to be displayed. Only the MYC token balance was shown.
- **Fix:** The panel now reads the ETH balance through the MetaMask provider and shows "ETH balance (gas)".
- **Verification:** Browser E2E step 17 (`1,000 ETH`).

## TC-10: Raw MetaMask / ethers errors
- **Severity:** Medium
- **Module:** `lib/eth.js`, `pages/Contracts.jsx`
- **Description:** "Insufficient funds", ERC-20 `ERC20InsufficientBalance` reverts and other reverts surfaced as raw ethers messages. OpenZeppelin custom errors couldn't be decoded.
- **Root cause:**
  - The human-readable ABI had no error fragments.
  - The error mapping handled only user rejection.
  - Nothing was checked before sending.
- **Fix:**
  - Added custom error fragments to the ABI.
  - Clear messages for rejection, insufficient gas (including Ganache's "enough funds" wording), insufficient tokens, generic reverts and network errors.
  - Pre-send checks against the token and ETH balances.
- **Verification:** Browser E2E: "rejected request handled (nothing sent)" and "insufficient gas / tokens handled before sending" (account drained with `evm_setAccountBalance`).

## TC-11: Account switching and disconnect persistence
- **Severity:** Low
- **Module:** `pages/Contracts.jsx`
- **Description:** Switching accounts in MetaMask didn't update the profile's linked address. MetaMask versions that can't revoke permissions silently reconnected after a reload, ignoring Disconnect.
- **Fix:** `accountsChanged` now updates the balances and the linked address and shows a toast. Disconnect is remembered in `localStorage` until the user connects again.
- **Verification:** Browser E2E: "account switch updates UI and linked address" and "disconnect persists after reload".

## TC-12: Lost transaction hash when tracking failed
- **Severity:** Medium
- **Module:** `pages/Contracts.jsx`
- **Description:** If MetaMask broadcast a transfer but `POST /contracts/transactions/track/` failed (e.g. backend down), the user saw only an error toast. The hash of a transaction that *was* sent was lost.
- **Fix:** Show an "untracked" notice with the transaction hash and the backend error.
- **Verification:** Code review and frontend build. **This path was not exercised by an automated test.**

## TC-13: API outage at page load logged the user out
- **Severity:** High
- **Module:** `context/AuthContext.jsx`, `components/Layout.jsx`
- **Description:** If Django was down when the page loaded, the stored tokens were discarded, or the user was sent to the login page.
- **Root cause:** Session restore treated any error as an invalid session.
- **Fix:** Tokens are cleared only on HTTP 401. Otherwise a "Cannot reach the TrustChain API" screen with **Retry** is shown, and the session is kept.
- **Verification:** Browser E2E (Django actually stopped and restarted): "API outage shows a retry screen and keeps the session" and "Retry restores the dashboard without logging in again".

## TC-14: Empty error messages hid failures and crashed the Dashboard
- **Severity:** High
- **Module:** `api/client.js`, `hooks/useApi.js`
- **Description:** With Django down, the Dashboard threw a React TypeError, and TC-13's fix still redirected to login.
- **Root cause:** Vite's dev proxy answers with an **empty-body HTTP 500** when Django is unreachable. `errorMessage()` returned that empty string, and since `""` is falsy, every `if (error)` check treated the failure as success:
  - pages rendered with `data === null` and crashed;
  - the session guard saw no connection error.
- **Fix:**
  - `errorMessage()` never returns an empty string, and an empty or HTML 5xx is reported as "Cannot reach the TrustChain API".
  - A failed *background* refresh keeps the data already on screen instead of replacing the page with an error.
- **Verification:** The same E2E outage tests; "no runtime page errors" across all browser runs.

## TC-15: Invalid nested interactive markup and dead links
- **Severity:** Low
- **Module:** `components/ui.jsx`, `components/TransactionTable.jsx`, 7 pages
- **Description:**
  - 11 `<button>` elements were nested inside `<a>` (invalid HTML, and a double tab stop for keyboard users).
  - Block Details "Previous" and "Next" linked to `#` on the first and last block.
  - Transaction rows were clickable by mouse only.
- **Fix:**
  - A new `LinkButton` component (a link styled as a button) replaces all 11 pairs.
  - Disabled navigation uses real disabled buttons.
  - Each row's hash is now a real link.
- **Verification:** grep finds 0 nested pairs; frontend build; browser E2E navigation and search checks.

## TC-16: Horizontal overflow on phones and in tamper results
- **Severity:** Medium
- **Module:** 28 grid containers across the pages
- **Description:**
  - At 390 px width the dashboard overflowed horizontally by **268 px**.
  - On desktop, the tamper-detection chain view pushed past its panel.
- **Root cause:** CSS grid items default to `min-width: auto`, so a 640 px-wide table or a `min-w-max` chain strip widened its track. The desktop `minmax(0,…)` fix didn't cover the phone layout, which had no explicit column template.
- **Fix:** Every grid now has a shrinkable base column (`grid-cols-1` = `minmax(0,1fr)`, and `minmax(0,…)` tracks at larger breakpoints). Wide content scrolls inside its panel.
- **Verification:** Browser E2E: 0 px overflow on 13 pages at 390 px. The desktop tamper view was checked by screenshot.

## TC-17: Ledger records editable through Django admin
- **Severity:** Low
- **Module:** `transactions/admin.py`, `blockchain/admin.py`, `wallet/admin.py`
- **Description:** A superuser could add or delete Transactions, Blocks and MiningRewards (rewriting history behind the validator's back). Adding a Wallet without key material crashed.
- **Fix:** Ledger models are append-only in admin; wallets can't be added there.
- **Verification:** As a real superuser: add/delete transaction, add/delete block, delete reward and add wallet all return **403**; viewing a transaction returns **200**.

## TC-18: No database-level ledger invariants
- **Severity:** Low
- **Module:** `transactions/models.py`, `blockchain/models.py`, migrations `transactions/0002`, `blockchain/0003`
- **Description:** Only application code guaranteed core rules. A bug or manual SQL could create a confirmed transaction outside a block, two coinbase rewards in one block, or two blocks with the same parent (a fork).
- **Fix:** Added constraints:
  - `tx_block_matches_status`: confirmed ⇔ in a block at a position;
  - `tx_one_reward_per_block`;
  - `block_unique_previous_hash`.
- **Verification:**
  - The migrations were applied to the existing dev database after a backup; all existing data satisfied the constraints.
  - `test_database_rejects_inconsistent_ledger_rows`.
  - Full suite passes on SQLite and PostgreSQL.

## TC-19: Redundant count queries
- **Severity:** Low
- **Module:** `explorer/views.py`
- **Fix:** One aggregate replaces separate confirmed, pending and failed counts.
- **Verification:** Measured: network stats 11 → 8 queries, dashboard 25 → 23. No N+1 patterns: every list endpoint uses 1–5 queries regardless of size.

## TC-20: Genesis mined inside a user request
- **Severity:** Low
- **Module:** `blockchain/apps.py`
- **Description:** At difficulty 22, the first API request on a fresh database mined the genesis block before responding (0.9 s observed, several seconds possible).
- **Fix:** The genesis block is mined during `python manage.py migrate` (`post_migrate`), and the migrate output reports it. Lazy creation remains as a fallback.
- **Verification:** Migrate output "Mined genesis block … (difficulty 23)"; `test_genesis_exists_right_after_migrate`.

## TC-21: CPU-heavy endpoints not rate limited
- **Severity:** Low
- **Module:** `blockchain/views.py`, `settings.py`
- **Description:** Full-chain validation and the tamper demo with re-mining (about 2 s of CPU each at difficulty 22) could be requested without limit.
- **Fix:** A scoped throttle `heavy` of 60 requests per minute.
- **Verification:** Configuration review. Throttling is disabled in the test settings, so this was **not load-tested**.

## TC-22: Test dependencies required a C compiler on Windows
- **Severity:** High
- **Module:** `backend/requirements-dev.txt`
- **Description:** The README command `pip install -r requirements.txt -r requirements-dev.txt` would fail on most Windows laptops ("Microsoft Visual C++ 14.0 or greater is required").
- **Root cause:** `eth-tester[py-evm]` pulls in `eth-hash[pysha3]` → `safe-pysha3`, which publishes **no wheels for any platform**. It compiled silently on Linux, which has gcc.
- **Fix:** List `eth-tester` and `py-evm` directly, without the extra. Keccak is already provided by `eth-hash[pycryptodome]` (from web3), which has wheels.
- **Verification:**
  - `pip download --only-binary=:all: --platform win_amd64` resolves fully for Python **3.10, 3.11, 3.12, 3.13 and 3.14**.
  - A clean wheel-only venv (compiling forbidden) installed everything and passed all 117 tests (9 live skipped).
  - Both npm lock files contain the Windows native packages for Hardhat (EDR), esbuild and Rollup.

## TC-23: Out-of-range block numbers reached the database
- **Severity:** Low
- **Module:** `explorer/views.py`, `blockchain/services.py`
- **Description:** Search and block detail passed unbounded integers to the database. SQLite tolerated them, but on PostgreSQL that is an `integer out of range` error.
- **Fix:** Numbers outside 0 … 2^31−1 return 404.
- **Verification:** `test_out_of_range_block_numbers_are_not_found` (on SQLite and PostgreSQL).

## TC-24: Documentation gaps
- **Severity:** Low
- **Module:** `README.md`
- **Description:** On Node 22, Ganache 7.9.2 prints "Cannot find module '../binaries/uws_linux_x64_127.node'". It is harmless: it bundles native binaries only for Node 16/18/20 and falls back to a built-in server. The README listed Python 3.10–3.13.
- **Fix:** Troubleshooting entry for the message; Python range updated to 3.10–3.14 (verified in TC-22); audit test commands added.
- **Verification:** Documentation change.

---

## Checked and found working (no change needed)
- **Double spending:** 10 simultaneous sends against 50 MYC → exactly 5 accepted. Balances can't go negative (application checks, conditional updates and a database check constraint).
- **Data and statistics:** no fake statistics, placeholder transactions or hardcoded records were found. The dashboard balance matches the API exactly (browser E2E).
- **Key handling:** password hashing (Django PBKDF2); wallet keys AES-256-GCM-encrypted with scrypt; no key material in any API response, admin page or log.
- **Data access:** all queries go through the Django ORM (no raw SQL); CORS is limited to the frontend origins.
- **Contract access control:** `mint` is `onlyOwner` and registry writes require `REGISTRAR_ROLE` (Hardhat tests and live Ganache tests).
- **Hash calculations:** block hashes, Merkle roots, transaction hashes and the PoW target are all recomputed independently in tests and by the validator.
- **Deployment:** both paths work against live Ganache, Django Web3.py (`deploy_contracts`) and Hardhat (`deploy.js` + `.env` addresses).

## Remaining known limitations and security notes
1. **JWTs in `localStorage`.** Readable by any script injected through an XSS bug. Acceptable for a local demo; production should use httpOnly cookies.
2. **Logout does not cut short the access token.** Logout revokes the refresh token, but the current access token stays valid until it expires (at most 30 minutes). A password change ends every session immediately (TC-02).
3. **Server-side signing.** The private key is decrypted in server memory for one signature. A production wallet would sign in the browser. `/api/transactions/broadcast/` already accepts externally signed transactions.
4. **Dev-only secret key.** A hardcoded `SECRET_KEY` is used only when `DJANGO_DEBUG=true` and no key is set. With debug off, the server refuses to start without `DJANGO_SECRET_KEY`.
5. **Faucet race.** Two simultaneous faucet requests for the same address can both pass the cooldown check (test tokens only).
6. **Transaction tracking attribution.** Any authenticated user can track a MyCoin transaction hash, and it is attributed to them in contract history. It doesn't affect balances or receipts.
7. **Single-process mining registry.** Live mining progress lives in memory, so run Django as one process (`runserver`), as documented.
8. **Public notes.** Transaction notes are public on the simulation ledger, by design (stated in the Send form).

## Files modified by the audit

Totals from git: 57 files changed, 1871 insertions(+), 168 deletions(-).

**Added (7)**
- `BUG_REPORT.md`
- `TEST_REPORT.md`
- `backend/accounts/authentication.py`
- `backend/accounts/migrations/0002_user_session_version.py`
- `backend/blockchain/migrations/0003_ledger_integrity_constraints.py`
- `backend/smartcontracts/test_live_ganache.py`
- `backend/transactions/migrations/0002_ledger_integrity_constraints.py`

**Modified (50)**
- `.gitignore`
- `README.md`
- `backend/accounts/models.py`
- `backend/accounts/serializers.py`
- `backend/accounts/services.py`
- `backend/accounts/tests.py`
- `backend/accounts/views.py`
- `backend/api/testing.py`
- `backend/blockchain/admin.py`
- `backend/blockchain/apps.py`
- `backend/blockchain/core.py`
- `backend/blockchain/jobs.py`
- `backend/blockchain/models.py`
- `backend/blockchain/services.py`
- `backend/blockchain/tests.py`
- `backend/blockchain/views.py`
- `backend/explorer/tests.py`
- `backend/explorer/views.py`
- `backend/requirements-dev.txt`
- `backend/smartcontracts/services.py`
- `backend/smartcontracts/tests.py`
- `backend/smartcontracts/web3_client.py`
- `backend/transactions/admin.py`
- `backend/transactions/models.py`
- `backend/transactions/tests.py`
- `backend/trustchain/settings.py`
- `backend/wallet/admin.py`
- `docs/API.md`
- `docs/ARCHITECTURE.md`
- `frontend/src/api/client.js`
- `frontend/src/components/Layout.jsx`
- `frontend/src/components/TransactionTable.jsx`
- `frontend/src/components/ui.jsx`
- `frontend/src/context/AuthContext.jsx`
- `frontend/src/hooks/useApi.js`
- `frontend/src/lib/eth.js`
- `frontend/src/pages/BlockDetails.jsx`
- `frontend/src/pages/Contracts.jsx`
- `frontend/src/pages/Dashboard.jsx`
- `frontend/src/pages/Landing.jsx`
- `frontend/src/pages/Mining.jsx`
- `frontend/src/pages/Profile.jsx`
- `frontend/src/pages/Receive.jsx`
- `frontend/src/pages/Register.jsx`
- `frontend/src/pages/Send.jsx`
- `frontend/src/pages/Settings.jsx`
- `frontend/src/pages/TransactionDetails.jsx`
- `frontend/src/pages/Transactions.jsx`
- `frontend/src/pages/Validation.jsx`
- `frontend/src/pages/Wallet.jsx`

No files were deleted. The UI design was kept; frontend changes are functional fixes. The dev database was backed up before each migration and kept, not reset.
