import { CheckCircle2, Droplets, FileCode2, Loader2, LogOut, Plug, PlusCircle, RefreshCw, Rocket, Send, ShieldAlert, ShieldCheck, Wallet, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage } from "../api/client";
import { Button, ConfirmDialog, EmptyState, ErrorState, Field, Hash, Notice, PageHeader, Panel, SkeletonRows, StatusBadge } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import useApi from "../hooks/useApi";
import * as eth from "../lib/eth";
import { formatNumber, fromBaseUnits, shortHash, timeAgo } from "../lib/format";

const DISCONNECTED_KEY = "trustchain.metamask.disconnected";

/** Polls the backend until the node returns a receipt. Never reports success without one. */
function useReceiptTracker(onSettled) {
  const [tracked, setTracked] = useState(null);
  const timer = useRef(null);
  const track = useCallback(
    (record) => {
      setTracked(record);
      clearInterval(timer.current);
      if (record.status !== "pending") return onSettled?.(record);
      timer.current = setInterval(async () => {
        try {
          const { data } = await api.get(`/contracts/transactions/${record.tx_hash}/`);
          setTracked(data);
          if (data.status !== "pending") {
            clearInterval(timer.current);
            onSettled?.(data);
          }
        } catch {
          // keep polling; the node may be busy
        }
      }, 1500);
    },
    [onSettled]
  );
  useEffect(() => () => clearInterval(timer.current), []);
  return [tracked, track];
}

function ReceiptStatus({ record }) {
  if (!record) return null;
  if (record.status === "untracked") {
    return (
      <Notice tone="warning" className="mt-4" data-testid="receipt-status">
        MetaMask sent the transaction, but the backend could not record it: {record.error}
        <div className="mt-2 text-xs text-muted">
          Transaction hash: <Hash value={record.tx_hash} head={14} tail={10} />
        </div>
      </Notice>
    );
  }
  return (
    <div data-testid="receipt-status" className={`mt-4 rounded-xl border p-4 text-sm ${record.status === "confirmed" ? "border-teal/40 bg-teal/5" : record.status === "failed" ? "border-rose/40 bg-rose/5" : "border-amber/40 bg-amber/5"}`}>
      <div className="flex items-center gap-2">
        {record.status === "pending" ? <Loader2 className="h-4 w-4 animate-spin text-amber" /> : record.status === "confirmed" ? <CheckCircle2 className="h-4 w-4 text-teal" /> : <XCircle className="h-4 w-4 text-rose" />}
        <span>
          {record.status === "pending" && "Submitted. Waiting for the transaction receipt…"}
          {record.status === "confirmed" && `Confirmed by receipt in block ${record.block_number} (gas used ${formatNumber(record.gas_used)}).`}
          {record.status === "failed" && (record.error || "The transaction reverted on-chain.")}
        </span>
      </div>
      <div className="mt-2 text-xs text-muted">
        Transaction hash: <Hash value={record.tx_hash} head={14} tail={10} />
      </div>
    </div>
  );
}

function MetaMaskPanel({ status, onActivity }) {
  const { user, refreshUser } = useAuth();
  const [account, setAccount] = useState(null);
  const [chainId, setChainId] = useState(null);
  const [balance, setBalance] = useState(null);
  const [ethBal, setEthBal] = useState(null);
  const [busy, setBusy] = useState("");
  const [transfer, setTransfer] = useState({ to: "", amount: "" });
  const [confirmOpen, setConfirmOpen] = useState(false);
  const token = status.token;
  const expectedChain = status.network.chain_id;
  const wrongNetwork = account && chainId !== expectedChain;

  const refreshBalance = useCallback(async () => {
    if (!account || !token || wrongNetwork) {
      setBalance(null);
      setEthBal(null);
      return;
    }
    const [tokenResult, ethResult] = await Promise.allSettled([api.get(`/contracts/token/balance/${account}/`), eth.ethBalance(account)]);
    setBalance(tokenResult.status === "fulfilled" ? tokenResult.value.data.formatted : null);
    setEthBal(ethResult.status === "fulfilled" ? ethResult.value : null);
  }, [account, token, wrongNetwork]);

  const settled = useCallback(
    (record) => {
      if (record.status === "confirmed") toast.success("Receipt confirmed the transaction");
      if (record.status === "failed") toast.error("Transaction failed on-chain");
      refreshBalance();
      onActivity();
    },
    [refreshBalance, onActivity]
  );
  const [tracked, track] = useReceiptTracker(settled);

  useEffect(() => {
    if (!eth.hasMetaMask()) return undefined;
    // Respect an earlier Disconnect even if this MetaMask version cannot revoke access.
    if (!localStorage.getItem(DISCONNECTED_KEY)) eth.currentAccount().then(setAccount).catch(() => setAccount(null));
    eth.currentChainId().then(setChainId).catch(() => setChainId(null));
    const onAccounts = (accs) => {
      if (localStorage.getItem(DISCONNECTED_KEY)) return;
      const next = accs[0] || null;
      setAccount(next);
      if (next) {
        toast(`MetaMask switched to ${next.slice(0, 6)}…${next.slice(-4)}`);
        linkRef.current?.(next);
      }
    };
    const onChain = (id) => setChainId(parseInt(id, 16));
    window.ethereum.on?.("accountsChanged", onAccounts);
    window.ethereum.on?.("chainChanged", onChain);
    return () => {
      window.ethereum.removeListener?.("accountsChanged", onAccounts);
      window.ethereum.removeListener?.("chainChanged", onChain);
    };
  }, []);

  useEffect(() => {
    refreshBalance();
  }, [refreshBalance]);

  const linkRef = useRef(null);
  linkRef.current = linkToProfile;

  async function linkToProfile(address) {
    if (!address || user?.profile?.ethereum_address?.toLowerCase() === address.toLowerCase()) return;
    try {
      await api.patch("/auth/me/", { profile: { ethereum_address: address } });
      refreshUser();
    } catch {
      // linking is a convenience; ignore failures
    }
  }

  async function connect() {
    setBusy("connect");
    try {
      const acc = await eth.requestAccount();
      localStorage.removeItem(DISCONNECTED_KEY);
      setAccount(acc);
      setChainId(await eth.currentChainId());
      await linkToProfile(acc);
      toast.success("MetaMask connected");
    } catch (err) {
      toast.error(eth.metaMaskError(err));
    } finally {
      setBusy("");
    }
  }

  async function disconnect() {
    await eth.revokeAccess();
    localStorage.setItem(DISCONNECTED_KEY, "1");
    setAccount(null);
    setBalance(null);
    setEthBal(null);
    toast("MetaMask disconnected from TrustChain");
  }

  async function switchNetwork() {
    setBusy("switch");
    try {
      const rpc = status.network.rpc_url?.startsWith("http") ? status.network.rpc_url : "http://127.0.0.1:8545";
      await eth.switchToChain(expectedChain, rpc);
      setChainId(await eth.currentChainId());
    } catch (err) {
      toast.error(eth.metaMaskError(err));
    } finally {
      setBusy("");
    }
  }

  async function faucet() {
    setBusy("faucet");
    try {
      const { data } = await api.post("/contracts/token/faucet/", { address: account });
      track(data);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy("");
    }
  }

  async function sendTokens() {
    setConfirmOpen(false);
    setBusy("transfer");
    let hash = null;
    try {
      hash = await eth.sendTokenTransfer(token.address, transfer.to.trim(), transfer.amount);
    } catch (err) {
      toast.error(eth.metaMaskError(err));
      setBusy("");
      return;
    }
    toast("Signed in MetaMask. Waiting for the receipt…");
    setTransfer({ to: "", amount: "" });
    try {
      const { data } = await api.post("/contracts/transactions/track/", { tx_hash: hash });
      track(data);
    } catch (err) {
      // The transaction was already broadcast by MetaMask; keep showing its hash.
      track({ tx_hash: hash, status: "untracked", error: errorMessage(err) });
    } finally {
      setBusy("");
    }
  }

  function reviewTransfer(e) {
    e.preventDefault();
    const amount = Number(transfer.amount);
    if (!eth.isAddress(transfer.to.trim())) return toast.error("Enter a valid 0x recipient address.");
    if (!(amount > 0)) return toast.error("Enter an amount greater than zero.");
    if (balance !== null && amount > Number(balance)) return toast.error(`You only have ${balance} MYC in this account.`);
    if (ethBal !== null && Number(ethBal) === 0) return toast.error("This account has no ETH to pay for gas. Import a funded Ganache account.");
    setConfirmOpen(true);
  }

  if (!eth.hasMetaMask()) {
    return (
      <Panel title="MetaMask">
        <EmptyState icon={Wallet} title="MetaMask was not detected">
          Install the MetaMask browser extension, import one of the Ganache accounts using its private key, then reload this page. See
          the README for step-by-step instructions.
        </EmptyState>
      </Panel>
    );
  }

  return (
    <Panel
      title="MetaMask"
      description="Your Ethereum account. Keys stay inside MetaMask."
      action={
        account ? (
          <Button size="sm" variant="ghost" icon={LogOut} onClick={disconnect}>Disconnect</Button>
        ) : (
          <Button size="sm" icon={Plug} onClick={connect} loading={busy === "connect"}>Connect MetaMask</Button>
        )
      }
    >
      {!account ? (
        <p className="text-sm text-muted">Connect MetaMask to view your MYC token balance, request test tokens and transfer tokens.</p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-muted">Ethereum address</dt>
              <dd><Hash value={account} head={8} tail={6} /></dd>
            </div>
            <div>
              <dt className="text-muted">Network ID</dt>
              <dd className={wrongNetwork ? "text-rose" : "text-teal"}>{chainId ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted">ETH balance (gas)</dt>
              <dd className="tabular-nums">{ethBal !== null ? `${Number(ethBal).toLocaleString("en-US", { maximumFractionDigits: 4 })} ETH` : "—"}</dd>
            </div>
            <div>
              <dt className="text-muted">MYC token balance</dt>
              <dd className="tabular-nums">{balance !== null ? `${balance} MYC` : "—"}</dd>
            </div>
          </dl>
          {wrongNetwork && (
            <Notice tone="warning" className="mt-4">
              MetaMask is on chain {chainId}, but the backend is connected to chain {expectedChain}.{" "}
              <button className="link" onClick={switchNetwork} disabled={busy === "switch"}>Switch MetaMask to Ganache</button>
            </Notice>
          )}
          {!wrongNetwork && token && (
            <>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" icon={Droplets} onClick={faucet} loading={busy === "faucet"}>Request test MYC</Button>
                <Button size="sm" variant="secondary" icon={PlusCircle} onClick={() => eth.watchToken(token.address).catch((e) => toast.error(eth.metaMaskError(e)))}>
                  Add MYC to MetaMask
                </Button>
                <Button size="sm" variant="ghost" icon={RefreshCw} onClick={refreshBalance}>Refresh balance</Button>
              </div>
              <form className="mt-5 grid grid-cols-1 gap-3 border-t border-line pt-5 sm:grid-cols-[minmax(0,1fr)_160px_auto] sm:items-end" onSubmit={reviewTransfer}>
                <Field label="Transfer test tokens to" htmlFor="tt-to">
                  <input id="tt-to" className="field font-mono text-[13px]" placeholder="0x…" value={transfer.to} onChange={(e) => setTransfer({ ...transfer, to: e.target.value })} />
                </Field>
                <Field label="Amount (MYC)" htmlFor="tt-amount">
                  <input id="tt-amount" className="field tabular-nums" inputMode="decimal" value={transfer.amount} onChange={(e) => setTransfer({ ...transfer, amount: e.target.value.replace(/[^0-9.]/g, "") })} />
                </Field>
                <Button type="submit" icon={Send} loading={busy === "transfer"}>Transfer</Button>
              </form>
            </>
          )}
          <ReceiptStatus record={tracked} />
        </>
      )}
      <ConfirmDialog open={confirmOpen} onClose={() => setConfirmOpen(false)} onConfirm={sendTokens} title="Transfer MYC tokens?" confirmLabel="Open MetaMask">
        Send <strong className="text-snow">{transfer.amount} MYC</strong> (ERC-20 on chain {expectedChain}) to{" "}
        <span className="font-mono text-snow">{shortHash(transfer.to, 10, 8)}</span>. MetaMask will ask you to sign. The transfer counts as successful only
        after its receipt confirms it.
      </ConfirmDialog>
    </Panel>
  );
}

function SecurityPanel({ onActivity }) {
  const { user } = useAuth();
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [mint, setMint] = useState({ to: "", amount: "" });
  const [minting, setMinting] = useState(false);

  async function check() {
    setBusy(true);
    try {
      const { data } = await api.post("/contracts/token/unauthorized-mint-check/", {});
      setResult(data);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function doMint(e) {
    e.preventDefault();
    setMinting(true);
    try {
      const { data } = await api.post("/contracts/token/mint/", mint);
      if (data.status === "confirmed") toast.success(`Minted ${mint.amount} MYC. Receipt confirmed in block ${data.block_number}.`);
      else toast.error(data.error || "Mint did not confirm");
      setMint({ to: "", amount: "" });
      onActivity();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setMinting(false);
    }
  }

  return (
    <Panel title="Minting access control" description="mint() is restricted to the contract owner by OpenZeppelin Ownable.">
      <Button size="sm" variant="secondary" icon={ShieldAlert} onClick={check} loading={busy}>Try minting as a non-owner</Button>
      {result && (
        <div className={`mt-4 rounded-xl border p-4 text-sm ${result.rejected ? "border-teal/40 bg-teal/5" : "border-rose/40 bg-rose/5"}`}>
          <div className="flex items-center gap-2">
            {result.rejected ? <ShieldCheck className="h-4 w-4 text-teal" /> : <XCircle className="h-4 w-4 text-rose" />}
            {result.rejected ? "Rejected by the contract, as expected" : "Mint was not rejected"}
          </div>
          <div className="mt-2 space-y-1 text-xs text-muted">
            <div>Caller: <span className="font-mono">{result.caller}</span></div>
            <div>Owner: <span className="font-mono">{result.owner}</span></div>
            <div className="break-all">Revert: <span className="font-mono text-snow/80">{result.reason}</span></div>
          </div>
        </div>
      )}
      {user?.is_staff && (
        <form onSubmit={doMint} className="mt-5 grid grid-cols-1 gap-3 border-t border-line pt-5 sm:grid-cols-[1fr_120px_auto] sm:items-end">
          <Field label="Mint to (admin only)" htmlFor="mint-to">
            <input id="mint-to" className="field font-mono text-[13px]" placeholder="0x…" value={mint.to} onChange={(e) => setMint({ ...mint, to: e.target.value })} required />
          </Field>
          <Field label="Amount" htmlFor="mint-amount">
            <input id="mint-amount" className="field" value={mint.amount} onChange={(e) => setMint({ ...mint, amount: e.target.value })} required />
          </Field>
          <Button type="submit" loading={minting}>Mint</Button>
        </form>
      )}
    </Panel>
  );
}

export default function Contracts() {
  const { user } = useAuth();
  const status = useApi("/contracts/status/");
  const activity = useApi("/contracts/transactions/", { params: { page_size: 6 } });
  const events = useApi("/contracts/events/", { params: { page_size: 8 } });
  const [syncing, setSyncing] = useState(false);
  const [deploying, setDeploying] = useState(false);

  const refreshActivity = useCallback(() => {
    activity.reload(true);
    status.reload(true);
  }, [activity, status]);

  async function syncEvents() {
    setSyncing(true);
    try {
      const { data } = await api.post("/contracts/events/sync/");
      toast.success(`Synced to block ${data.latest_block}: ${data.events_stored} new event(s)`);
      events.reload(true);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSyncing(false);
    }
  }

  async function deploy() {
    setDeploying(true);
    try {
      await api.post("/contracts/deploy/");
      toast.success("Contracts deployed. Receipts confirmed.");
      status.reload();
      activity.reload(true);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setDeploying(false);
    }
  }

  if (status.loading) return <SkeletonRows rows={8} />;
  if (status.error) return <ErrorState message={status.error} onRetry={status.reload} />;
  const s = status.data;
  const net = s.network;
  const allDeployed = s.contracts.length > 0 && s.contracts.every((c) => c.deployed);

  return (
    <>
      <PageHeader
        title="Smart contracts"
        description="Solidity contracts on an Ethereum-compatible Ganache network. This is separate from the Python simulation ledger."
        actions={<Button variant="secondary" icon={RefreshCw} onClick={() => status.reload()}>Refresh</Button>}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Panel title="Ganache connection">
          <div className="flex items-center gap-2.5">
            <span className={`h-2.5 w-2.5 rounded-full ${net.connected ? "bg-teal" : "bg-rose"}`} />
            <span className={net.connected ? "text-teal" : "text-rose"}>{net.connected ? "Connected" : "Not connected"}</span>
          </div>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between gap-3"><dt className="text-muted">RPC URL</dt><dd className="font-mono text-[13px]">{net.rpc_url}</dd></div>
            {net.connected && (
              <>
                <div className="flex justify-between gap-3"><dt className="text-muted">Connected network (chain ID)</dt><dd className={net.chain_id_matches ? "" : "text-amber"}>{net.chain_id}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-muted">Latest Ethereum block</dt><dd className="tabular-nums">{formatNumber(net.latest_block)}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-muted">Node</dt><dd className="truncate text-right">{net.client_version}</dd></div>
                {s.operator_address && <div className="flex justify-between gap-3"><dt className="text-muted">Backend operator</dt><dd><Hash value={s.operator_address} head={8} tail={6} /></dd></div>}
              </>
            )}
          </dl>
          {!net.connected && (
            <Notice tone="warning" className="mt-4">
              Start Ganache with <code className="font-mono text-xs">npm run ganache</code> in the <code className="font-mono text-xs">contracts</code> folder, then refresh.
              <div className="mt-1 break-all text-xs text-muted">{net.error}</div>
            </Notice>
          )}
        </Panel>

        <Panel title="Active contracts">
          {!net.connected ? (
            <p className="text-sm text-muted">Contract information appears once the backend can reach Ganache.</p>
          ) : (
            <>
              <ul className="space-y-3">
                {s.contracts.map((c) => (
                  <li key={c.name} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-deep px-3 py-2.5">
                    <span className="flex items-center gap-2 text-sm"><FileCode2 className="h-4 w-4 text-violet-soft" /> {c.name}</span>
                    {c.deployed ? <Hash value={c.address} head={10} tail={8} /> : <span className="text-sm text-amber">Not deployed</span>}
                  </li>
                ))}
              </ul>
              {!allDeployed && (
                <Notice tone="warning" className="mt-4">
                  {s.contracts.find((c) => !c.deployed)?.message}
                  {user?.is_staff && (
                    <div className="mt-3">
                      <Button size="sm" icon={Rocket} onClick={deploy} loading={deploying}>Deploy contracts now</Button>
                    </div>
                  )}
                </Notice>
              )}
              {s.token && (
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                  <div><dt className="text-muted">Token</dt><dd>{s.token.name} ({s.token.symbol})</dd></div>
                  <div><dt className="text-muted">MyCoin token supply</dt><dd className="tabular-nums">{Number(s.token.total_supply_formatted).toLocaleString("en-US")}</dd></div>
                  <div><dt className="text-muted">Decimals</dt><dd>{s.token.decimals}</dd></div>
                  <div><dt className="text-muted">Registry records</dt><dd>{s.registry?.total_records ?? "—"}</dd></div>
                </dl>
              )}
            </>
          )}
        </Panel>
      </div>

      {net.connected && allDeployed && (
        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <MetaMaskPanel status={s} onActivity={refreshActivity} />
          <SecurityPanel onActivity={refreshActivity} />
        </div>
      )}

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Recent contract interactions" padded={false} action={<Link to="/contracts/history" className="text-sm text-violet-soft hover:underline">Full history</Link>}>
          {activity.loading ? (
            <div className="p-5"><SkeletonRows rows={4} /></div>
          ) : activity.data?.results.length ? (
            <ul className="divide-y divide-line">
              {activity.data.results.map((r) => (
                <li key={r.tx_hash} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div className="min-w-0">
                    <div><span className="font-mono text-[13px]">{r.function}</span> <span className="text-muted">on {r.contract_name}</span></div>
                    <div className="text-xs text-muted">{shortHash(r.tx_hash, 10, 6)}, {timeAgo(r.created_at)}{r.contract_name === "MyCoin" && r.amount ? `, ${fromBaseUnits(r.amount)} MYC` : ""}</div>
                  </div>
                  <StatusBadge status={r.status} />
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No contract interactions yet">Request test tokens or register a transaction to create one.</EmptyState>
          )}
        </Panel>
        <Panel
          title="Latest contract events"
          padded={false}
          action={<Button size="sm" variant="secondary" icon={RefreshCw} onClick={syncEvents} loading={syncing} disabled={!net.connected}>Sync events</Button>}
        >
          {events.loading ? (
            <div className="p-5"><SkeletonRows rows={4} /></div>
          ) : events.data?.results.length ? (
            <ul className="divide-y divide-line">
              {events.data.results.map((ev) => (
                <li key={ev.id} className="px-5 py-3 text-sm">
                  <div className="flex items-center justify-between gap-3">
                    <span><span className="font-medium">{ev.event_name}</span> <span className="text-muted">from {ev.contract_name}</span></span>
                    <span className="text-xs text-muted">block {ev.block_number}</span>
                  </div>
                  <div className="mt-1 truncate font-mono text-xs text-muted" title={JSON.stringify(ev.args)}>
                    {Object.entries(ev.args)
                      .map(([k, v]) => {
                        if (ev.contract_name === "MyCoin" && k === "value") return `value=${fromBaseUnits(v)} MYC`;
                        return `${k}=${typeof v === "string" && v.length > 18 ? shortHash(v, 8, 4) : v}`;
                      })
                      .join("  ")}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No events stored yet">Press Sync events to read Transfer and registry events from the chain.</EmptyState>
          )}
        </Panel>
      </div>
    </>
  );
}
