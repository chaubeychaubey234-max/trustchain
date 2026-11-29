import { motion } from "framer-motion";
import { Pickaxe, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import Logo from "../components/Logo";
import { useAuth } from "../context/AuthContext";

const DIFFICULTY = 3;
const GENESIS_PREV = "0".repeat(64);

async function sha256(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const blockInput = (index, prev, data, nonce) => `${index}|${prev}|${data}|${nonce}`;

const INITIAL = [
  { data: "Genesis", nonce: 0 },
  { data: "alice pays bob 10 MYC", nonce: 0 },
  { data: "bob pays carol 4 MYC", nonce: 0 },
];

/**
 * A three-block chain that hashes and mines in your browser (Web Crypto SHA-256).
 * Edit any block's data and every block after it loses its link.
 */
function LiveChainDemo() {
  const [blocks, setBlocks] = useState(INITIAL);
  const [hashes, setHashes] = useState([]);
  const [mining, setMining] = useState(null); // { index, nonce }
  const cancel = useRef(false);

  const recompute = useCallback(async (list) => {
    const out = [];
    let prev = GENESIS_PREV;
    for (let i = 0; i < list.length; i++) {
      const hash = await sha256(blockInput(i, prev, list[i].data, list[i].nonce));
      out.push({ hash, prev });
      prev = hash;
    }
    setHashes(out);
  }, []);

  useEffect(() => {
    recompute(blocks);
  }, [blocks, recompute]);

  const mine = useCallback(
    async (index) => {
      cancel.current = false;
      const prev = index === 0 ? GENESIS_PREV : hashes[index - 1]?.hash;
      const target = "0".repeat(DIFFICULTY);
      let nonce = 0;
      setMining({ index, nonce });
      while (!cancel.current) {
        for (let k = 0; k < 250; k++, nonce++) {
          const hash = await sha256(blockInput(index, prev, blocks[index].data, nonce));
          if (hash.startsWith(target)) {
            setBlocks((list) => list.map((b, i) => (i === index ? { ...b, nonce } : b)));
            setMining(null);
            return;
          }
        }
        setMining({ index, nonce });
        await new Promise((r) => requestAnimationFrame(r));
      }
      setMining(null);
    },
    [blocks, hashes]
  );

  useEffect(() => () => (cancel.current = true), []);

  async function mineAll() {
    // Mine sequentially: each block's hash depends on the one before it.
    let list = [...blocks];
    let prev = GENESIS_PREV;
    for (let i = 0; i < list.length; i++) {
      let nonce = 0;
      setMining({ index: i, nonce });
      for (;;) {
        const hash = await sha256(blockInput(i, prev, list[i].data, nonce));
        if (hash.startsWith("0".repeat(DIFFICULTY))) {
          list[i] = { ...list[i], nonce };
          prev = hash;
          break;
        }
        nonce++;
        if (nonce % 250 === 0) {
          setMining({ index: i, nonce });
          await new Promise((r) => requestAnimationFrame(r));
        }
      }
    }
    setBlocks(list);
    setMining(null);
  }

  return (
    <div className="rounded-2xl border border-line bg-deep/80 p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          Live in your browser: SHA-256, difficulty {DIFFICULTY} (hash must start with {"0".repeat(DIFFICULTY)}).
        </p>
        <div className="flex gap-2">
          <button onClick={mineAll} disabled={Boolean(mining)} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-violet px-3 text-sm font-medium text-white hover:bg-violet-soft disabled:opacity-50">
            <Pickaxe className="h-3.5 w-3.5" /> Mine all
          </button>
          <button onClick={() => setBlocks(INITIAL)} disabled={Boolean(mining)} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line px-3 text-sm text-muted hover:text-snow disabled:opacity-50">
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </button>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {blocks.map((block, i) => {
          const h = hashes[i];
          const mined = h?.hash.startsWith("0".repeat(DIFFICULTY));
          const linked = i === 0 || (h && hashes[i - 1] && h.prev === hashes[i - 1].hash);
          const valid = mined && linked && (i === 0 || isChainValid(hashes, i - 1));
          const isMining = mining?.index === i;
          return (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.15 + i * 0.12 }}
              className={`rounded-xl border p-3 transition-colors ${valid ? "border-teal/50 bg-teal/[0.04]" : "border-rose/50 bg-rose/[0.04]"}`}
            >
              <div className="flex items-center justify-between text-sm">
                <span className="font-semibold">Block {i}</span>
                <span className={`text-xs ${valid ? "text-teal" : "text-rose"}`}>{isMining ? "mining…" : valid ? "valid" : "invalid"}</span>
              </div>
              <label className="mt-2 block text-2xs text-muted" htmlFor={`demo-data-${i}`}>
                Data
              </label>
              <input
                id={`demo-data-${i}`}
                value={block.data}
                disabled={Boolean(mining)}
                onChange={(e) => setBlocks((list) => list.map((b, j) => (j === i ? { ...b, data: e.target.value } : b)))}
                className="field mt-1 h-8 py-0 text-[13px]"
              />
              <dl className="mt-2 space-y-1 font-mono text-[11px] leading-4">
                <div className="flex justify-between gap-2">
                  <dt className="font-sans text-muted">Nonce</dt>
                  <dd className="tabular-nums">{isMining ? mining.nonce : block.nonce}</dd>
                </div>
                <div>
                  <dt className="font-sans text-muted">Previous</dt>
                  <dd className={`truncate ${linked ? "text-snow/60" : "text-rose"}`}>{h?.prev.slice(0, 24) ?? "…"}…</dd>
                </div>
                <div>
                  <dt className="font-sans text-muted">Hash</dt>
                  <dd className={`truncate ${mined ? "text-teal" : "text-rose"}`}>{h?.hash.slice(0, 24) ?? "…"}…</dd>
                </div>
              </dl>
              <button
                onClick={() => mine(i)}
                disabled={Boolean(mining) || (i > 0 && !isChainValid(hashes, i - 1))}
                title={i > 0 && !isChainValid(hashes, i - 1) ? "Mine the previous block first" : "Find a nonce for this block"}
                className="mt-3 h-7 w-full rounded-md border border-line text-xs text-muted transition-colors hover:border-violet hover:text-snow disabled:opacity-40"
              >
                Mine block {i}
              </button>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}

function isChainValid(hashes, upTo) {
  for (let i = 0; i <= upTo; i++) {
    const h = hashes[i];
    if (!h || !h.hash.startsWith("0".repeat(DIFFICULTY))) return false;
    if (i > 0 && h.prev !== hashes[i - 1].hash) return false;
  }
  return true;
}

const STEPS = [
  ["Create an account", "You get a MyCoin wallet with a secp256k1 key pair. The private key is encrypted with your password."],
  ["Mine a block", "Run Proof-of-Work on the server and watch the nonce climb. The block reward is your first 50 MYC."],
  ["Send MyCoin", "Review the transfer, unlock your key with your password, and sign. It waits in the pending pool."],
  ["Validate the chain", "Re-check every hash, link, signature and balance, then tamper with a copy and see where it breaks."],
  ["Anchor on Ethereum", "Register a transaction in the Solidity TransactionRegistry on Ganache and verify it from the contract."],
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="ledger-grid min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Logo />
        <nav className="flex items-center gap-2">
          {user ? (
            <Link to="/dashboard" className="rounded-lg bg-violet px-4 py-2 text-sm font-medium text-white hover:bg-violet-soft">
              Open dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className="rounded-lg px-3 py-2 text-sm text-muted hover:text-snow">
                Log in
              </Link>
              <Link to="/register" className="rounded-lg bg-violet px-4 py-2 text-sm font-medium text-white hover:bg-violet-soft">
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-5">
        <section className="pb-14 pt-10 sm:pt-16">
          <div className="max-w-3xl">
            <h1 className="text-4xl leading-[1.1] sm:text-5xl">A blockchain you can take apart.</h1>
            <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
              TrustChain is a working cryptocurrency simulation for learning. Sign MyCoin transfers with your own keys, mine blocks with
              Proof-of-Work, then change an old block and watch validation find it. Solidity contracts on a local Ganache network anchor
              the results on an Ethereum-compatible chain.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link to={user ? "/dashboard" : "/register"} className="rounded-lg bg-violet px-5 py-3 text-[15px] font-medium text-white hover:bg-violet-soft">
                {user ? "Open dashboard" : "Create a wallet"}
              </Link>
              <a href="#how" className="rounded-lg border border-line px-5 py-3 text-[15px] text-snow hover:bg-panel">
                See how it works
              </a>
            </div>
          </div>
          <div className="mt-12">
            <p className="mb-3 text-sm text-snow/80">Try it: edit the data in block 1, then mine it again.</p>
            <LiveChainDemo />
          </div>
        </section>

        <section className="grid grid-cols-1 gap-4 border-t border-line py-14 md:grid-cols-2">
          <div className="rounded-2xl border border-line bg-panel p-6">
            <div className="flex items-center gap-2 text-violet-soft">
              <span className="h-2 w-2 rounded-full bg-violet" /> Simulation ledger
            </div>
            <h2 className="mt-3 text-xl">A blockchain written in Python</h2>
            <p className="mt-2 text-muted">
              Blocks, SHA-256 hashing, Merkle roots, Proof-of-Work and ECDSA-signed transactions, built from scratch in Django. MyCoin
              balances here exist only in this simulation.
            </p>
          </div>
          <div className="rounded-2xl border border-line bg-panel p-6">
            <div className="flex items-center gap-2 text-teal">
              <span className="h-2 w-2 rounded-full bg-teal" /> Ethereum (Ganache)
            </div>
            <h2 className="mt-3 text-xl">Real Solidity contracts</h2>
            <p className="mt-2 text-muted">
              An ERC-20 MyCoin test token for MetaMask, and a TransactionRegistry that stores verification data for simulation
              transactions. Success is shown only after a transaction receipt confirms it.
            </p>
          </div>
        </section>

        <section id="how" className="border-t border-line py-14">
          <h2 className="text-2xl">A full walkthrough, in order</h2>
          <ol className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-5">
            {STEPS.map(([title, body], i) => (
              <li key={title} className="border-l border-line pl-4">
                <div className="text-sm tabular-nums text-violet-soft">Step {i + 1}</div>
                <h3 className="mt-1 text-[15px]">{title}</h3>
                <p className="mt-1.5 text-sm text-muted">{body}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="border-t border-line py-8 text-center text-sm text-muted">
        TrustChain is an educational project. MyCoin has no monetary value and no real cryptocurrency is used.
      </footer>
    </div>
  );
}
