# TrustChain: Secure Blockchain Transaction Platform

TrustChain is an educational cryptocurrency simulation. It has two parts that are deliberately kept separate:

| | Simulation ledger | Ethereum (Ganache) |
|---|---|---|
| What it is | A blockchain written from scratch in Python (Django) | Real Solidity contracts on a local Ethereum-compatible chain |
| Currency | **MyCoin** simulation coins, created only by mining | **MYC ERC-20 test token** (OpenZeppelin) used with MetaMask |
| Addresses | `MYC` + 40 hex chars (secp256k1 key, encrypted server-side) | `0x…` Ethereum accounts (keys stay in MetaMask / Ganache) |
| Consensus | SHA-256 Proof-of-Work you can watch live | Ganache instant mining |
| Used for | Wallets, signed transfers, mining, explorer, validation, tamper demo | ERC-20 transfers, and anchoring ledger transactions in `TransactionRegistry` |

**How they relate:** the Python chain is the system of record for MyCoin. Any confirmed (or pending) ledger transaction can be *anchored* to the `TransactionRegistry` contract. That writes its hash, sender, receiver, amount, time and status to Ethereum. Anyone can then check the ledger against an independent, tamper-evident record. The ERC-20 token is a separate test token and is never mixed with simulation balances.

> No real money or real cryptocurrency is used anywhere. Never put real wallet keys into this project.

| Dashboard | Live Proof-of-Work mining | Tamper detection |
|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Mining](docs/screenshots/mining-live.png) | ![Tamper detection](docs/screenshots/tamper-detection.png) |

---

## 1. Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10 – 3.14 | Tick "Add python.exe to PATH" in the installer. All dependencies install from prebuilt wheels (no C compiler needed) |
| Node.js | 20 or 22 LTS (18 also works) | Includes `npm` / `npx`. Tested with Node 22 |
| MetaMask | latest | Browser extension (Chrome, Edge, Brave or Firefox) |
| Ganache | installed by `npm install` in `contracts/` | Or the Ganache desktop app |
| PostgreSQL | optional | SQLite is the default |

## 2. Folder structure

```
trustchain/
├── README.md
├── BUG_REPORT.md                 audit: every bug, root cause, fix, verification
├── TEST_REPORT.md                audit: every executed test and its result
├── docs/
│   ├── API.md                    REST API reference
│   ├── ARCHITECTURE.md           design, data model, security notes
│   └── screenshots/
├── backend/                      Django + DRF
│   ├── manage.py
│   ├── requirements.txt
│   ├── requirements-dev.txt      eth-tester for contract integration tests
│   ├── .env.example
│   ├── trustchain/               settings, urls, shared domain errors
│   ├── accounts/                 User, UserProfile, JWT auth (session versioning), password change
│   ├── wallet/                   Wallet model, secp256k1 keys, AES-GCM key encryption
│   ├── transactions/             Transaction model, canonical signing, double-spend checks
│   ├── blockchain/               Block, MiningReward, PoW core, mining jobs, validator, tamper demo
│   │   └── management/commands/  mine_block, validate_chain
│   ├── explorer/                 blocks, search, chain view, network stats
│   ├── smartcontracts/           SmartContract, ContractTransaction, BlockchainEvent, Web3.py
│   │   ├── test_live_ganache.py  optional tests against a running Ganache
│   │   ├── artifacts/            compiled ABI + bytecode (exported from Hardhat)
│   │   └── management/commands/  deploy_contracts, listen_events
│   └── api/                      URL routing, dashboard, error handler, pagination
├── contracts/                    Solidity + Hardhat
│   ├── contracts/MyCoin.sol
│   ├── contracts/TransactionRegistry.sol
│   ├── scripts/deploy.js         Hardhat deployment (optional path)
│   ├── scripts/export-abi.js     copies ABI/bytecode into backend/
│   ├── test/                     Hardhat (Mocha/Chai) tests
│   └── hardhat.config.js         compiles offline with solc-js 0.8.24
└── frontend/                     React + Vite + Tailwind + Framer Motion + Recharts
    └── src/
        ├── api/client.js         Axios with JWT refresh
        ├── context/AuthContext.jsx
        ├── components/           Layout, ChainStrip, TransactionTable, UI kit
        ├── lib/eth.js            MetaMask helpers (ethers v6)
        └── pages/                17 pages + 404
```

## 3. Installation (Windows PowerShell)

Open PowerShell in the `trustchain` folder.

```powershell
# --- Backend ---------------------------------------------------------------
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# If activation is blocked:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env
cd ..

# --- Smart contracts -----------------------------------------------------------
cd contracts
npm install
npm run compile      # compiles Solidity and exports ABIs to backend/smartcontracts/artifacts
cd ..

# --- Frontend --------------------------------------------------------------------
cd frontend
npm install
cd ..
```

## 4. Database setup

### SQLite (default)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py createsuperuser    # optional: an admin can mint tokens and deploy from the UI
```

`migrate` also mines the genesis block. It prints `Mined genesis block …` and takes a few seconds at the default difficulty.

### PostgreSQL (optional)

```powershell
# In psql:  CREATE DATABASE trustchain;
# Then edit backend\.env:
#   DB_ENGINE=postgresql
#   POSTGRES_DB=trustchain
#   POSTGRES_USER=postgres
#   POSTGRES_PASSWORD=your-password
python manage.py migrate
```

To start the ledger from scratch with SQLite: stop Django, delete `backend\db.sqlite3`, run `python manage.py migrate` again.

## 5. Ganache setup

**Option A: Ganache CLI (recommended, installed with the contracts)**

```powershell
cd contracts
npm run ganache
```

This starts a deterministic chain on `http://127.0.0.1:8545` with **chain ID 1337** and 10 funded accounts. It saves the chain in `contracts\.ganache-db`, so deployed contracts survive a restart. Keep this window open. It prints the accounts and their private keys (test keys only). Use `npm run ganache:fresh` for a throw-away chain, or delete `.ganache-db`.

**Option B: Ganache desktop app.** Start a Quickstart workspace (port 7545, chain ID 1337). Then set `ETH_RPC_URL=http://127.0.0.1:7545` in `backend\.env` and use `npm run deploy:ganache-gui` if you deploy with Hardhat.

## 6. Smart contract deployment

Ganache must be running.

**Option A: Django + Web3.py (recommended).** Addresses are saved in the database automatically.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py deploy_contracts
```

**Option B: Hardhat.**

```powershell
cd contracts
npm run deploy:ganache
```

The script prints two lines. Paste them into `backend\.env`, then restart Django:

```
MYCOIN_CONTRACT_ADDRESS=0x...
REGISTRY_CONTRACT_ADDRESS=0x...
```

Whichever path you use, the deployer becomes the token **owner** (the only account allowed to mint) and the registry **admin/registrar**. If you used `npm run ganache:fresh` and restarted Ganache, deploy again. The Smart Contracts page tells you when the configured address has no code.

After you edit a `.sol` file: `npm run compile` (re-exports the ABIs), then deploy again.

## 7. Start the application

Use three PowerShell windows:

```powershell
# Window 1: Ethereum node
cd contracts; npm run ganache

# Window 2: Django API on http://127.0.0.1:8000
cd backend; .\.venv\Scripts\Activate.ps1; python manage.py runserver

# Window 3: React app on http://localhost:5173
cd frontend; npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` to Django, so no CORS setup is needed.

Optional: run `python manage.py listen_events` in a fourth window to store contract events continuously. The dashboard also has a **Sync events** button.

## 8. MetaMask connection

1. Install MetaMask and create (or open) a wallet.
2. **Add the Ganache network**: MetaMask → Networks → *Add a network manually*.
   - Network name: `Ganache (TrustChain)`
   - RPC URL: `http://127.0.0.1:8545`
   - Chain ID: `1337`
   - Currency symbol: `ETH`

   Alternatively, press **Connect MetaMask** on the Smart Contracts page. If MetaMask is on another chain, the page offers to switch and adds the network for you.
3. **Import a Ganache test account**: MetaMask → account menu → *Import account* → paste a private key that the Ganache window printed. Use account (1) or later. Account (0) is the backend operator and token owner. It holds 1000 test ETH for gas.
4. On **Smart contracts**: *Connect MetaMask* → *Request test MYC* (100 tokens from the operator) → *Add MYC to MetaMask* → transfer tokens to another `0x` address. Every transfer shows **Pending** until the backend reads the transaction receipt, then **Confirmed** (or **Failed** if it reverted).

If MetaMask shows a nonce error after you restart Ganache with a fresh chain, reset it: MetaMask → Settings → Advanced → *Clear activity tab data*.

The connected MetaMask address is saved to your profile as a public address only. TrustChain never asks for MetaMask keys, and MetaMask never sees your `MYC` simulation key.

## 9. Demonstration script (about 10 minutes)

1. **Landing page**: edit the data in block 1 of the live demo and watch blocks 1–2 turn red. Press *Mine all* to repair them.
2. **Register** two users (e.g. `asha`, `ravi`) in two browsers or a private window. Each one gets a wallet. Show *My wallet*: a public key, an address, and no private key anywhere.
3. **Mining** (as asha): press *Mine block*. Point out the live nonce counter, hash rate, the hashes being rejected, and the 50 MYC reward.
4. **Send** 12.5 MYC from asha to ravi's address (copy it from ravi's *Receive* page). Show the review step and the password prompt that unlocks the key for signing. Then show the transaction as **Pending**.
5. Try to overspend (insufficient balance), resend the same reviewed transfer (duplicate protection), and enter a wrong password (cannot sign).
6. **Mine** again (as ravi). The transfer becomes **Confirmed** and the balances update. Open the transaction: the hash and signature verify.
7. **Explorer**: search by block number, hash, transaction ID or address. Open a block to show the hash links in the chain view.
8. **Validation**: every check passes. Under *Tamper detection*, change the 12.5 MYC amount in block 2 to 9999. The page shows chain status *invalid*, invalid block #2, and the expected vs. actual hash. Turn on *Attacker re-mines the edited block*: the break moves to block #3. The real database is unchanged; validate again to prove it.
9. **Smart contracts**: Ganache status, contract addresses, token supply. Run *Try minting as a non-owner* (`OwnableUnauthorizedAccount` revert). Connect MetaMask, request test tokens, transfer tokens.
10. Back on the transaction from step 4: **Register on Ethereum**, then verify that the on-chain record matches the ledger. *Sync events* shows `TransactionRegistered`.

Command-line extras: `python manage.py validate_chain` and `python manage.py mine_block <username>`.

## 10. Running the tests

```powershell
# Backend checks
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check

# Django: 108 tests. Auth, sessions, wallet crypto, signing, double spend
# (including multi-threaded concurrency), mining, validation, a full tamper matrix,
# explorer, and Web3.py contract integration on an in-process EVM
python manage.py test

# Optional: 9 live tests against a running Ganache (pending/confirmed/failed receipts,
# registry, events, operator private key, Hardhat-deployed contracts, node outage)
$env:TRUSTCHAIN_LIVE_RPC = "http://127.0.0.1:8545"
python manage.py test smartcontracts.test_live_ganache
# extra paths: $env:TRUSTCHAIN_LIVE_OPERATOR_KEY = "<a Ganache private key>"
#              $env:TRUSTCHAIN_LIVE_HARDHAT_DEPLOYMENT = "..\contracts\deployments\ganache.json"
Remove-Item Env:TRUSTCHAIN_LIVE_RPC

# Solidity: 18 Hardhat tests (deployment, ERC-20 transfers, minting access control,
# registry registration, duplicates, roles, status transitions)
cd ..\contracts
npm run compile
npm test

# Frontend production build
cd ..\frontend
npm run build
```

The default test run needs no Ganache: contract integration tests use `eth-tester` (from `requirements-dev.txt`). Tests use a temporary file database (`backend\test_db.sqlite3`, deleted afterwards), so they never touch `db.sqlite3`.

The full audit, with every bug found, its root cause and the fix, is in `BUG_REPORT.md`. Every executed test and its result is in `TEST_REPORT.md`.

## 11. Verified working features

All of these were exercised against a live Ganache 7.9.2 node, the Django dev server and the React app:

- [x] Registration, login, JWT refresh, logout (refresh token blacklisted), protected routes, profile edit, password change (wallet key re-encrypted)
- [x] Wallet created automatically: secp256k1 key pair, `MYC…` address, AES-256-GCM encrypted private key (scrypt, password-derived). No key material is ever returned by the API
- [x] Send flow: receiver lookup, preview/review, password-unlocked ECDSA signing, server-side signature verification, Pending status
- [x] Rejections: insufficient balance (422), double spend against pending transfers (422), duplicate client reference (409), replayed signed transaction (409), invalid signature (400), wrong password (403)
- [x] Proof-of-Work mining in a background thread with live nonce, hash rate, hash trail and progress; atomic block commit; balances updated; 50 MYC coinbase reward; tampered pending transactions rejected as Failed
- [x] Explorer: block list, block details, search by number, block hash, transaction hash, transaction ID or address; connected-chain visual; smart-contract records tab; network statistics
- [x] Validation: block hashes, previous-hash links, PoW targets, Merkle roots, transaction hashes, signatures, duplicates/replays, ordering, balance replay vs. stored balances
- [x] Tamper detection on an isolated copy: invalid block number, error, expected vs. actual hash, re-mine attack; database verified unchanged
- [x] Solidity: MyCoin ERC-20 (owner-only mint), TransactionRegistry (roles, duplicates, final statuses, events)
- [x] Deployment by Web3.py (`deploy_contracts`) and by Hardhat (`deploy.js`)
- [x] Faucet transfer, staff mint, unauthorized-mint dry run with decoded revert, registry anchoring and on-chain verification, status update, event sync, MetaMask transfer tracking. Success is shown only from receipts
- [x] MetaMask UI flow (connect, network check and switch, balance, faucet, ERC-20 transfer, receipt confirmation), driven through the real page code against Ganache with an EIP-1193 provider
- [x] All 17 pages render with loading skeletons, empty states, error states, toasts and confirmation dialogs; responsive down to phone width

## 12. Known limitations

- **Single-node simulation.** There is no peer-to-peer network or fork choice. Concurrent mining is prevented with a process-wide lock, so run Django as a single process (`runserver`) for the live mining progress. The job registry is in memory.
- **Server-side signing.** For usability, the server decrypts the user's key in memory (with their password) to sign. A production wallet would sign in the browser. `POST /api/transactions/broadcast/` already accepts transactions signed elsewhere.
- **No password recovery.** The password encrypts the wallet key, so a forgotten password means a lost wallet (as with a real non-custodial wallet). Password *change* works.
- **JWTs in localStorage.** Fine for a local demo. A production deployment should use httpOnly cookies.
- **Logout and access tokens.** Logout revokes the refresh token, but the current access token stays valid until it expires (at most 30 minutes). Changing the password ends every session immediately.
- **No transaction fees and no difficulty retargeting.** Difficulty is a fixed setting; each block stores the difficulty it was mined at.
- **Ganache only.** The contracts are for local test networks. Do not deploy them to a public network.
- **MetaMask was not run as a real extension in automated testing.** Its browser path was exercised with an EIP-1193 stand-in that forwards to Ganache. Real MetaMask follows the same calls.

## 13. Troubleshooting

| Problem | Fix |
|---|---|
| `Cannot reach the TrustChain API` | Start Django: `python manage.py runserver` (port 8000) |
| Smart Contracts page says *Not connected* | Start Ganache (`npm run ganache`); check `ETH_RPC_URL` in `backend\.env` |
| *No contract code found at …* | Ganache was reset. Run `python manage.py deploy_contracts` again |
| *is not deployed on chain 1337* | Contracts not deployed yet. See section 6 |
| MetaMask is on the wrong network | Press *Switch MetaMask to Ganache* on the Smart Contracts page |
| Mining takes too long on a slow laptop | Set `MINING_DIFFICULTY=20` in `backend\.env` and restart Django |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Ganache prints `Cannot find module '../binaries/uws_…node'` | Harmless on Node 22: Ganache falls back to its built-in server and works normally. Node 20 LTS avoids the message |
| *Cannot reach the TrustChain API* screen with Retry | Django isn't running. Start it and press Retry; you stay logged in |
| *Your session ended* after changing the password | Expected: a password change logs out every other session |
| Mining page says *Another miner is busy* | Another user is mining the next block. The button unlocks when they finish |

See `docs/API.md` for every endpoint and `docs/ARCHITECTURE.md` for the design.
