import { Blocks, CheckCircle2, Clock, Coins, ListOrdered, Pickaxe, Send, ShieldAlert, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import ChainStrip from "../components/ChainStrip";
import TransactionTable from "../components/TransactionTable";
import { EmptyState, ErrorState, Hash, PageHeader, Panel, Skeleton, SkeletonRows, Stat, LinkButton } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import useApi from "../hooks/useApi";
import { formatAmount, formatNumber, timeAgo } from "../lib/format";

function ActivityChart({ series }) {
  const data = series.map((d) => ({
    day: new Date(d.date).toLocaleDateString("en-IN", { day: "numeric", month: "short" }),
    Received: Number(d.received),
    Sent: Number(d.sent),
    Mined: Number(d.mined),
  }));
  const empty = data.every((d) => !d.Received && !d.Sent && !d.Mined);
  if (empty) {
    return (
      <EmptyState icon={Pickaxe} title="No confirmed activity in the last 14 days" action={<LinkButton to="/mining" size="sm">Mine a block</LinkButton>}>
        Mining a block pays you a reward and is the quickest way to see this chart fill in.
      </EmptyState>
    );
  }
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }} barGap={2}>
          <CartesianGrid stroke="#24314A" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="day" tick={{ fill: "#94A3B8", fontSize: 12 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: "#94A3B8", fontSize: 12 }} axisLine={false} tickLine={false} />
          <Tooltip
            cursor={{ fill: "rgba(148,163,184,0.06)" }}
            contentStyle={{ background: "#121A2B", border: "1px solid #24314A", borderRadius: 10, fontSize: 13 }}
            labelStyle={{ color: "#F5F7FA" }}
            formatter={(value) => `${formatAmount(value)} MYC`}
          />
          <Legend wrapperStyle={{ fontSize: 12, color: "#94A3B8" }} iconType="circle" iconSize={8} />
          <Bar dataKey="Mined" stackId="in" fill="#6C63FF" radius={[0, 0, 0, 0]} />
          <Bar dataKey="Received" stackId="in" fill="#00D4AA" radius={[4, 4, 0, 0]} />
          <Bar dataKey="Sent" fill="#F2626B" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function HealthPanel({ health }) {
  const ok = health.valid;
  return (
    <Panel
      title="Blockchain health"
      action={
        <Link to="/validation" className="text-sm text-violet-soft hover:underline">
          Full report
        </Link>
      }
    >
      <div className="flex items-center gap-3">
        <div className={`rounded-xl p-2.5 ${ok ? "bg-teal/10 text-teal" : "bg-rose/10 text-rose"}`}>
          {ok ? <ShieldCheck className="h-6 w-6" /> : <ShieldAlert className="h-6 w-6" />}
        </div>
        <div>
          <div className={`text-lg font-semibold ${ok ? "text-teal" : "text-rose"}`}>{ok ? "Chain is valid" : "Integrity problem found"}</div>
          <div className="text-sm text-muted">
            {health.blocks_checked} blocks and {health.transactions_checked} transactions checked in {health.duration_ms} ms
          </div>
        </div>
      </div>
      <ul className="mt-4 grid grid-cols-1 gap-1.5 text-sm sm:grid-cols-2">
        {health.checks.map((check) => (
          <li key={check.key} className="flex items-center gap-2">
            <CheckCircle2 className={`h-3.5 w-3.5 ${check.passed ? "text-teal" : "text-rose"}`} />
            <span className={check.passed ? "text-snow/80" : "text-rose"}>{check.label}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const interval = user?.profile?.auto_refresh === false ? 0 : 10000;
  const { data, error, loading, reload } = useApi("/dashboard/", { interval });
  const chain = useApi("/explorer/chain/?limit=6", { interval });

  if (error) return <ErrorState message={error} onRetry={reload} />;
  const tx = data?.transactions;
  const net = data?.network;

  return (
    <>
      <PageHeader
        title={`Hello, ${user?.profile?.display_name || user?.username}`}
        description="Your MyCoin wallet and the state of the TrustChain simulation ledger."
        actions={
          <>
            <LinkButton to="/mining" variant="secondary" icon={Pickaxe}>Mine block</LinkButton>
            <LinkButton to="/send" icon={Send}>Send MyCoin</LinkButton>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,2fr)]">
        <section className="rounded-2xl border border-violet/30 bg-panel p-6">
          <div className="text-sm text-muted">Total wallet balance</div>
          {loading ? (
            <Skeleton className="mt-3 h-10 w-48" />
          ) : (
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-4xl font-semibold tabular-nums">{formatAmount(data.wallet.confirmed_balance, { decimals: 8 })}</span>
              <span className="text-muted">MYC</span>
            </div>
          )}
          {!loading && (
            <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-muted">Available to send</dt>
                <dd className="tabular-nums">{formatAmount(data.wallet.available_balance, { decimals: 8 })}</dd>
              </div>
              <div>
                <dt className="text-muted">Incoming, pending</dt>
                <dd className="tabular-nums text-amber">+{formatAmount(data.wallet.pending_incoming, { decimals: 8 })}</dd>
              </div>
            </dl>
          )}
          <div className="mt-5 border-t border-line pt-4">
            <div className="text-xs text-muted">Wallet address</div>
            {loading ? <Skeleton className="mt-1 h-5 w-full" /> : <Hash value={data.wallet.address} head={14} tail={10} to="/wallet" />}
          </div>
        </section>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Stat label="Total transactions" icon={ListOrdered} value={formatNumber(tx?.total)} loading={loading} />
          <Stat label="Confirmed" icon={CheckCircle2} tone="teal" value={formatNumber(tx?.confirmed)} loading={loading} />
          <Stat label="Pending" icon={Clock} tone="amber" value={formatNumber(tx?.pending)} loading={loading} />
          <Stat label="Latest block height" icon={Blocks} value={net ? `#${net.block_height}` : "—"} loading={loading} hint={net && `mined ${timeAgo(net.latest_block_time)}`} />
          <Stat label="Mining rewards" icon={Coins} tone="violet" value={data ? formatAmount(data.mining.total_rewards) : "—"} loading={loading} hint={data && `${data.mining.blocks_mined} blocks mined by you`} />
          <Stat label="Failed" icon={ShieldAlert} tone={tx?.failed ? "rose" : "default"} value={formatNumber(tx?.failed)} loading={loading} />
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel title="Wallet activity" description="Confirmed MYC per day, last 14 days">
          {loading ? <Skeleton className="h-64 w-full" /> : <ActivityChart series={data.activity} />}
        </Panel>
        {loading ? <Panel title="Blockchain health"><SkeletonRows rows={4} /></Panel> : <HealthPanel health={data.health} />}
      </div>

      <Panel className="mt-4" title="Latest blocks" description="Each block stores the hash of the one before it." action={<Link to="/explorer" className="text-sm text-violet-soft hover:underline">Open explorer</Link>}>
        {chain.loading ? <Skeleton className="h-28 w-full" /> : chain.error ? <ErrorState message={chain.error} onRetry={chain.reload} /> : <ChainStrip blocks={chain.data} />}
      </Panel>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel title="Recent transactions" padded={false} action={<Link to="/transactions" className="text-sm text-violet-soft hover:underline">View all</Link>}>
          {loading ? (
            <div className="p-5"><SkeletonRows rows={4} /></div>
          ) : data.recent_transactions.length ? (
            <TransactionTable transactions={data.recent_transactions} compact />
          ) : (
            <EmptyState title="No transactions yet">Mine a block to earn your first MyCoin, then send some to another wallet.</EmptyState>
          )}
        </Panel>
        <Panel title="Network statistics">
          {loading ? (
            <SkeletonRows rows={5} />
          ) : (
            <dl className="space-y-2.5 text-sm">
              {[
                ["Wallets", formatNumber(net.wallets)],
                ["Circulating supply", `${formatAmount(net.circulating_supply)} MYC`],
                ["Transfers confirmed (24h)", `${formatAmount(net.transfer_volume_24h)} MYC`],
                ["Pending pool", `${net.pending_transactions} tx`],
                ["Avg. block interval", net.average_block_interval_s ? `${net.average_block_interval_s} s` : "—"],
                ["Avg. hash rate", `${formatNumber(net.average_hash_rate)} H/s`],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3">
                  <dt className="text-muted">{k}</dt>
                  <dd className="tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
          )}
        </Panel>
      </div>
    </>
  );
}
