# TrustChain architecture

## Layers

```
React (Vite) ──HTTP/JSON──▶ Django REST Framework views (thin)
                                   │
                                   ▼
                     services.py per app (business rules, DB transactions)
                        │                         │
                        ▼                         ▼
        blockchain/core.py, transactions/       smartcontracts/web3_client.py
        signing.py, wallet/crypto.py            (Web3.py) ──JSON-RPC──▶ Ganache
        (pure functions: hashing, PoW,                                  │
         Merkle, ECDSA, validation)                                    ▼
                                                     MyCoin.sol, TransactionRegistry.sol
```

- **Views** validate input with serializers and call one service function.
- **Services** hold the rules and raise domain errors (`trustchain/errors.py`). `api/exceptions.py` maps those errors to HTTP status codes.
- **Pure modules** never touch the database. That is why the validator can check either the real ledger or an isolated, tampered copy.

## Data model

| Model | Key fields | Constraints |
|---|---|---|
| `accounts.User` | username, unique email, hashed password | |
| `accounts.UserProfile` | display_name, bio, ethereum_address (public), preferences | one per user |
| `wallet.Wallet` | address, public_key, encrypted_private_key, key salt/nonce, scrypt params, balance, next_nonce | unique address and public key; `balance >= 0` |
| `transactions.Transaction` | tx_id (UUID), kind, sender → Wallet (null = coinbase), receiver → Wallet, amount, note, nonce, timestamp, tx_hash, signature, status, block, position, client_reference | unique tx_hash, unique (sender, nonce), unique (sender, client_reference), unique (block, position), `amount > 0`, sender matches kind |
| `blockchain.Block` | index, timestamp, previous_hash, hash, merkle_root, nonce, difficulty, miner → Wallet, tx_count, size, mining time, attempts | unique index and hash; a miner is required except for genesis |
| `blockchain.MiningReward` | block (1:1), wallet, transaction (1:1), amount | |
| `smartcontracts.SmartContract` | name, address, chain_id, deployer, deploy tx/block, source, is_active, last_synced_block | unique (name, chain_id, address) |
| `smartcontracts.ContractTransaction` | Ethereum tx_hash, contract, function, origin, from/to, amount, status, block, gas, related ledger transaction | unique tx_hash |
| `smartcontracts.BlockchainEvent` | contract, event_name, tx_hash, log_index, block_number, args (JSON) | unique (tx_hash, log_index) |

The database also enforces the core ledger rules, independently of the application code:
- a transaction is confirmed if and only if it sits in a block at a position;
- each block has exactly one coinbase reward;
- no two blocks share a parent (`previous_hash` is unique), so a fork is impossible;
- balances and amounts are checked as non-negative and positive.

Ledger records are read-only in Django admin.

Addresses are not copied into transactions or blocks. They are read through foreign keys, so there is no duplicated data to drift out of sync.

## Simulation ledger

**Transaction hash and signature.** The payload is canonical JSON with these fields: `chain, kind, sender, receiver, amount (8 dp), note, nonce, timestamp (µs, UTC)`. `tx_hash = SHA-256(payload)`, and the signature is ECDSA over the same bytes. The `chain` field prevents replaying a transaction on another network. The per-sender `nonce` prevents replays on this one.

**Block hash.** `SHA-256(canonical_header + ":" + nonce)`. The header holds index, timestamp, previous_hash, merkle_root, difficulty, miner and tx_count. Proof-of-Work requires `hash <= target`, where the target has `difficulty` leading zero bits (as in Bitcoin). Each extra bit doubles the expected work.

**Mining pipeline** (`blockchain/services.mine_block`):

1. Fetch pending transfers, oldest first.
2. Re-verify each one's hash and signature against a running balance sheet. Invalid or overspending transfers are marked **Failed**.
3. Build the coinbase reward (position 0) and the Merkle root.
4. Search for a nonce in a background thread. Progress is reported for the live UI.
5. Commit everything in **one database transaction**:
   - check the chain tip has not changed;
   - create the block;
   - move balances with conditional `UPDATE … WHERE balance >= amount`;
   - mark the included transactions **Confirmed**;
   - credit the reward and create the `MiningReward`.

**Double-spend protection.** At admission, the sender's nonce is claimed with an `UPDATE` first. That serialises concurrent sends on both SQLite and PostgreSQL. The service then checks `confirmed balance - pending outgoing >= amount`. At mining time, balances are re-checked and the updates are conditional, so a balance can never go negative. The database also has a check constraint against it.

**Validator** (`blockchain/core.validate_chain`) checks:

- index order and timestamps;
- previous-hash links;
- recomputed transaction hashes;
- signatures, against the sender's public key, which must hash to the sender address;
- coinbase rules;
- Merkle root;
- recomputed block hash;
- the PoW target;
- duplicate hashes and reused nonces;
- a balance replay, which must never go negative and must equal the stored wallet balances.

**Tamper demo.** The service deep-copies the chain snapshot into memory, edits the copy, optionally re-mines the edited block, and validates both chains. Nothing is written to the database.

## Sessions and concurrency

- **Session revocation.** Every JWT carries the user's `session_version` as the `sv` claim. Changing the password increments it and blacklists all refresh tokens, so every existing session ends at once (`accounts/authentication.py`).
- **SQLite transactions.** SQLite runs with `transaction_mode = IMMEDIATE`. Each transaction takes the write lock at `BEGIN` and waits up to 30 s for it. That avoids the instant "database is locked" failures that deferred transactions hit when a read-then-write transaction upgrades its lock. PostgreSQL uses row locks.
- **Mining jobs.** One mining job runs at a time per process. The lock is released even if a job fails to start.

## Key management

- One secp256k1 key pair is generated per user at registration. The public key is stored, and the address is `MYC + SHA-256(pubkey)[:40]`.
- The private key is encrypted with **AES-256-GCM**. The key comes from **scrypt(password, per-wallet salt)** with an optional pepper. The wallet address is bound into the ciphertext as associated data, so a ciphertext cannot be moved to another wallet row.
- Signing needs the user's password. The key is decrypted in memory for one signature, the signature is verified, and the key is discarded. Changing the password re-encrypts the same key.
- No serializer, admin page or log outputs key material. MetaMask keys never touch the server, and simulation keys never touch MetaMask.

## Ethereum integration

- **MyCoin.sol**: OpenZeppelin `ERC20` + `Ownable`. The initial supply goes to the owner. `mint` is `onlyOwner` and emits `TokensMinted`.
- **TransactionRegistry.sol**: OpenZeppelin `AccessControl`. `REGISTRAR_ROLE` writes records. It rejects duplicate hashes and allows one status transition, Pending → Confirmed/Failed, after which the status is final. It emits `TransactionRegistered` and `TransactionStatusUpdated`. It stores only public data: no notes and no keys.
- **Web3.py layer.** The backend operator signs with `ETH_OPERATOR_PRIVATE_KEY`, or uses Ganache's unlocked account when that variable is empty. Sends are serialised to keep nonces ordered. Custom Solidity errors are decoded from the ABI. Contracts are resolved from env addresses or the latest active deployment, and the service checks that code exists at the address.
- **Receipt rule.** A `ContractTransaction` is `pending` until the node returns a receipt. `status == 1` means confirmed and `0` means failed. MetaMask transfers are tracked by hash. The backend decodes the `Transfer` event from the receipt instead of trusting what the browser sent.
