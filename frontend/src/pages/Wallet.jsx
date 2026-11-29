import { ArrowDownToLine, KeyRound, Lock, Send, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { DetailList, ErrorState, Hash, Notice, PageHeader, Panel, Skeleton, SkeletonRows, Stat, LinkButton } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount, formatDate } from "../lib/format";
import TransactionTable from "../components/TransactionTable";

export default function WalletPage() {
  const { data: w, error, loading, reload } = useApi("/wallet/", { interval: 15000 });
  const recent = useApi("/transactions/?page_size=5");

  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader
        title="My wallet"
        description="Your MyCoin wallet on the TrustChain simulation ledger."
        actions={
          <>
            <LinkButton to="/receive" variant="secondary" icon={ArrowDownToLine}>Receive</LinkButton>
            <LinkButton to="/send" icon={Send}>Send</LinkButton>
          </>
        }
      />
      <section className="rounded-2xl border border-line bg-panel p-6">
        <div className="text-sm text-muted">Wallet address</div>
        {loading ? <Skeleton className="mt-2 h-7 w-full max-w-xl" /> : <Hash value={w.address} full className="mt-1 text-lg" />}
        <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Confirmed balance" value={w && formatAmount(w.confirmed_balance, { decimals: 8 })} hint="MYC in mined blocks" loading={loading} />
          <Stat label="Available to send" tone="teal" value={w && formatAmount(w.available_balance, { decimals: 8 })} hint="Confirmed minus pending sends" loading={loading} />
          <Stat label="Pending outgoing" tone="amber" value={w && formatAmount(w.pending_outgoing, { decimals: 8 })} loading={loading} />
          <Stat label="Pending incoming" tone="amber" value={w && formatAmount(w.pending_incoming, { decimals: 8 })} loading={loading} />
        </div>
      </section>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Wallet details">
          {loading ? (
            <SkeletonRows rows={6} />
          ) : (
            <DetailList
              items={[
                ["Owner", `@${w.owner}`],
                ["Public key", <Hash key="pk" value={w.public_key} full />],
                ["Key algorithm", w.key_algorithm],
                ["Next nonce", <span key="n" className="tabular-nums">{w.next_nonce} <span className="text-muted">(transactions sent so far)</span></span>],
                ["Blocks mined", w.blocks_mined],
                ["Transactions", `${w.transaction_counts.total} total, ${w.transaction_counts.confirmed} confirmed, ${w.transaction_counts.pending} pending, ${w.transaction_counts.failed} failed`],
                ["Created", formatDate(w.created_at)],
              ]}
            />
          )}
        </Panel>
        <Panel title="How your keys are protected">
          <ul className="space-y-4 text-sm">
            <li className="flex gap-3">
              <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-violet-soft" />
              <span>A secp256k1 key pair was generated for you at registration. Your address is derived from the public key with SHA-256.</span>
            </li>
            <li className="flex gap-3">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-violet-soft" />
              <span>{loading ? "…" : w.key_storage}. The private key is never sent to the browser and is never stored in plaintext.</span>
            </li>
            <li className="flex gap-3">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-violet-soft" />
              <span>Each transfer asks for your password, unlocks the key in server memory for one signature, then discards it.</span>
            </li>
          </ul>
          <Notice tone="warning" className="mt-5">
            This MYC address is not an Ethereum address. Never import it into MetaMask, and never paste MetaMask keys here.
          </Notice>
        </Panel>
      </div>

      <Panel className="mt-4" title="Latest wallet transactions" padded={false} action={<Link to="/transactions" className="text-sm text-violet-soft hover:underline">Full history</Link>}>
        {recent.loading ? <div className="p-5"><SkeletonRows rows={3} /></div> : recent.data?.results.length ? <TransactionTable transactions={recent.data.results} compact /> : <p className="p-5 text-sm text-muted">No transactions yet.</p>}
      </Panel>
    </>
  );
}
