import { Anchor, ArrowLeft, CheckCircle2, CircleDashed, Link2, RefreshCw, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage } from "../api/client";
import { Button, ConfirmDialog, DetailList, ErrorState, Hash, Notice, PageHeader, Panel, SkeletonRows, StatusBadge } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount, formatDate } from "../lib/format";

function Lifecycle({ tx }) {
  const steps = [
    { label: "Signed", detail: formatDate(tx.timestamp), done: true },
    { label: "Pending pool", detail: tx.status === "pending" ? "Waiting for a miner" : "Left the pool", done: true },
    tx.status === "failed"
      ? { label: "Failed", detail: tx.failure_reason || "Rejected during mining", failed: true }
      : { label: "Confirmed", detail: tx.block_index != null ? `Block #${tx.block_index}, ${formatDate(tx.confirmed_at)}` : "Not yet", done: tx.status === "confirmed" },
  ];
  return (
    <ol className="flex flex-col gap-4 sm:flex-row sm:gap-0">
      {steps.map((s, i) => (
        <li key={s.label} className="flex flex-1 items-start gap-3 sm:flex-col sm:gap-2">
          <div className="flex items-center gap-2 sm:w-full">
            {s.failed ? <XCircle className="h-5 w-5 text-rose" /> : s.done ? <CheckCircle2 className="h-5 w-5 text-teal" /> : <CircleDashed className="h-5 w-5 animate-spin text-amber [animation-duration:3s]" />}
            {i < steps.length - 1 && <div className={`hidden h-px flex-1 sm:block ${steps[i + 1].done || steps[i + 1].failed ? "bg-teal/50" : "bg-line"}`} />}
          </div>
          <div>
            <div className="text-sm font-medium">{s.label}</div>
            <div className="text-xs text-muted">{s.detail}</div>
          </div>
        </li>
      ))}
    </ol>
  );
}

function EthereumAnchor({ tx, onChange }) {
  const verify = useApi(tx.kind === "transfer" ? `/contracts/registry/verify/${tx.tx_hash}/` : null);
  const [confirm, setConfirm] = useState(null); // "register" | "update"
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    const action = confirm;
    try {
      const url = action === "register" ? "/contracts/registry/register/" : "/contracts/registry/update-status/";
      const { data } = await api.post(url, { tx_id: tx.tx_id });
      if (data.status === "confirmed") toast.success(action === "register" ? "Registered on Ethereum. Receipt confirmed." : "On-chain status updated. Receipt confirmed.");
      else if (data.status === "failed") toast.error("The Ethereum transaction reverted.");
      else toast("Submitted. Waiting for the receipt…");
      verify.reload();
      onChange();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  if (tx.kind !== "transfer") {
    return <p className="text-sm text-muted">Block rewards are not anchored. Only transfers can be registered in the TransactionRegistry contract.</p>;
  }
  if (verify.loading) return <SkeletonRows rows={2} />;
  if (verify.error) {
    return (
      <Notice tone="warning" icon={Link2}>
        {verify.error} <button className="link ml-1" onClick={() => verify.reload()}>Retry</button>
      </Notice>
    );
  }
  const v = verify.data;
  return (
    <>
      {v.exists ? (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-sm">
            {v.matches_ledger ? <ShieldCheck className="h-5 w-5 text-teal" /> : <ShieldX className="h-5 w-5 text-rose" />}
            <span className={v.matches_ledger ? "text-teal" : "text-rose"}>
              {v.matches_ledger ? "On-chain record matches the simulation ledger" : "On-chain record does NOT match the ledger"}
            </span>
          </div>
          <DetailList
            items={[
              ["Registry contract", <Hash key="r" value={v.registry_address} head={10} tail={8} />],
              ["Chain ID", v.chain_id],
              ["Recorded amount", `${formatAmount(v.record.amount, { decimals: 8 })} MYC`],
              ["Recorded status", <StatusBadge key="s" status={v.record.status} />],
              ["Registered by", <Hash key="b" value={v.record.registered_by} head={10} tail={8} />],
              ["Registered at", formatDate(v.record.registered_at * 1000)],
              tx.registry_anchor && ["Ethereum tx", <Hash key="e" value={tx.registry_anchor.eth_tx_hash} head={12} tail={8} />],
            ]}
          />
          {v.can_update_status && (
            <Button size="sm" variant="secondary" icon={RefreshCw} onClick={() => setConfirm("update")}>
              Update on-chain status to {tx.status}
            </Button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted">
            This transaction is not registered on Ethereum yet. Registering writes its hash, addresses, amount, time and status to the
            TransactionRegistry contract on chain {v.chain_id}.
          </p>
          {tx.is_participant ? (
            <Button size="sm" icon={Anchor} onClick={() => setConfirm("register")}>
              Register on Ethereum
            </Button>
          ) : (
            <p className="text-xs text-muted">Only the sender or receiver can register it.</p>
          )}
        </div>
      )}
      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => !busy && setConfirm(null)}
        onConfirm={run}
        loading={busy}
        title={confirm === "register" ? "Register on Ethereum?" : "Update on-chain status?"}
        confirmLabel={confirm === "register" ? "Register" : "Update status"}
      >
        The backend operator account sends a transaction to the TransactionRegistry contract on Ganache. Success is shown only after
        the transaction receipt confirms it. No private data or keys are written on-chain.
      </ConfirmDialog>
    </>
  );
}

export default function TransactionDetails() {
  const { id } = useParams();
  const { data: tx, error, loading, reload } = useApi(`/transactions/${id}/`, { interval: 8000 });

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading) return <SkeletonRows rows={8} />;
  const v = tx.verification;
  return (
    <>
      <Link to="/transactions" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-snow">
        <ArrowLeft className="h-4 w-4" /> Transaction history
      </Link>
      <PageHeader
        title={tx.kind === "reward" ? "Block reward" : "Transfer"}
        description={<Hash value={tx.tx_hash} full />}
        actions={<StatusBadge status={tx.status} />}
      />
      <Panel className="mb-4">
        <Lifecycle tx={tx} />
      </Panel>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Details">
          <DetailList
            items={[
              ["Amount", <span key="a" className="text-lg font-semibold tabular-nums">{formatAmount(tx.amount, { decimals: 8 })} MYC</span>],
              ["Transaction ID", <Hash key="id" value={tx.tx_id} full />],
              ["Transaction hash", <Hash key="h" value={tx.tx_hash} full />],
              ["Sender", tx.kind === "reward" ? <span key="s" className="text-muted">COINBASE (new coins from mining)</span> : <span key="s" className="flex flex-col"><Hash value={tx.sender_address} head={14} tail={10} to={`/explorer?q=${tx.sender_address}`} /><span className="text-xs text-muted">@{tx.sender_username}</span></span>],
              ["Receiver", <span key="r" className="flex flex-col"><Hash value={tx.receiver_address} head={14} tail={10} to={`/explorer?q=${tx.receiver_address}`} /><span className="text-xs text-muted">@{tx.receiver_username}</span></span>],
              ["Timestamp", formatDate(tx.timestamp)],
              ["Nonce", tx.nonce],
              ["Note", tx.note || <span className="text-muted">None</span>],
              ["Block", tx.block_index != null ? <Link key="b" className="link" to={`/explorer/blocks/${tx.block_index}`}>#{tx.block_index}, position {tx.position}</Link> : <span className="text-muted">Not mined yet</span>],
              tx.status === "failed" && ["Failure reason", <span key="f" className="text-rose">{tx.failure_reason}</span>],
              ["Digital signature", tx.signature ? <Hash key="sig" value={tx.signature} full /> : <span className="text-muted">None (protocol reward)</span>],
            ]}
          />
        </Panel>
        <div className="space-y-4">
          <Panel title="Signature verification" description="Recomputed by the server just now">
            <ul className="space-y-3 text-sm">
              <li className="flex items-start gap-2.5">
                {v.hash_valid ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-teal" /> : <XCircle className="mt-0.5 h-4 w-4 text-rose" />}
                <span>{v.hash_valid ? "Hash matches the signed payload" : "Hash does NOT match the data. The transaction was modified."}</span>
              </li>
              <li className="flex items-start gap-2.5">
                {v.signature_valid === null ? <CircleDashed className="mt-0.5 h-4 w-4 text-muted" /> : v.signature_valid ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-teal" /> : <XCircle className="mt-0.5 h-4 w-4 text-rose" />}
                <span>{v.signature_message}</span>
              </li>
            </ul>
            <details className="mt-4 rounded-lg border border-line bg-deep">
              <summary className="cursor-pointer px-3 py-2 text-sm text-muted hover:text-snow">Signed payload ({v.algorithm})</summary>
              <pre className="scroll-thin overflow-x-auto border-t border-line p-3 font-mono text-xs leading-5 text-snow/80">{JSON.stringify(v.signed_payload, null, 2)}</pre>
            </details>
          </Panel>
          <Panel title="Ethereum anchor" description="TransactionRegistry contract on Ganache">
            <EthereumAnchor tx={tx} onChange={() => reload(true)} />
          </Panel>
        </div>
      </div>
    </>
  );
}
