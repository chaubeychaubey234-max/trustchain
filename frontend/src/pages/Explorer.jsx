import { Search, Wallet } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import ChainStrip from "../components/ChainStrip";
import TransactionTable from "../components/TransactionTable";
import { Button, EmptyState, ErrorState, Hash, PageHeader, Pagination, Panel, Skeleton, SkeletonRows, StatusBadge, Tabs } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount, formatNumber, fromBaseUnits, shortHash, timeAgo } from "../lib/format";

function WalletResult({ wallet }) {
  return (
    <Panel
      title={
        <span className="flex items-center gap-2">
          <Wallet className="h-4 w-4 text-violet-soft" /> Wallet @{wallet.username}
        </span>
      }
      description={<Hash value={wallet.address} full />}
      padded={false}
      className="mb-4"
    >
      <div className="grid grid-cols-2 gap-4 border-b border-line p-5 text-sm sm:grid-cols-4">
        <div><div className="text-muted">Confirmed balance</div><div className="tabular-nums">{formatAmount(wallet.balance, { decimals: 8 })} MYC</div></div>
        <div><div className="text-muted">Sent</div><div>{wallet.transactions_sent}</div></div>
        <div><div className="text-muted">Received</div><div>{wallet.transactions_received}</div></div>
        <div><div className="text-muted">Blocks mined</div><div>{wallet.blocks_mined}</div></div>
      </div>
      {wallet.recent_transactions.length ? <TransactionTable transactions={wallet.recent_transactions} showDirection={false} /> : <p className="p-5 text-sm text-muted">No transactions.</p>}
    </Panel>
  );
}

function BlocksTable() {
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useApi("/explorer/blocks/", { params: { page }, interval: 10000 });
  if (error) return <div className="p-5"><ErrorState message={error} onRetry={reload} /></div>;
  if (loading) return <div className="p-5"><SkeletonRows rows={8} /></div>;
  return (
    <>
      <div className="scroll-thin overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th className="px-5 py-2.5 font-medium">Block</th>
              <th className="px-3 py-2.5 font-medium">Hash</th>
              <th className="px-3 py-2.5 font-medium">Previous hash</th>
              <th className="px-3 py-2.5 font-medium">Miner</th>
              <th className="px-3 py-2.5 text-right font-medium">Nonce</th>
              <th className="px-3 py-2.5 text-right font-medium">Txs</th>
              <th className="px-3 py-2.5 text-right font-medium">Size</th>
              <th className="px-5 py-2.5 text-right font-medium">Time</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((b) => (
              <tr key={b.index} className="border-b border-line/60 last:border-0 hover:bg-deep/70">
                <td className="px-5 py-2.5"><Link to={`/explorer/blocks/${b.index}`} className="link font-medium">#{b.index}</Link></td>
                <td className="px-3 py-2.5 font-mono text-[13px] text-teal">{shortHash(b.hash, 10, 4)}</td>
                <td className="px-3 py-2.5 font-mono text-[13px] text-muted">{shortHash(b.previous_hash, 10, 4)}</td>
                <td className="px-3 py-2.5">{b.miner_username ? `@${b.miner_username}` : <span className="text-muted">Genesis</span>}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{formatNumber(b.nonce)}</td>
                <td className="px-3 py-2.5 text-right">{b.tx_count}</td>
                <td className="px-3 py-2.5 text-right tabular-nums text-muted">{formatNumber(b.size_bytes)} B</td>
                <td className="whitespace-nowrap px-5 py-2.5 text-right text-muted">{timeAgo(b.timestamp)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination page={data.page} pages={data.pages} onChange={setPage} />
    </>
  );
}

function ContractRecords() {
  const [page, setPage] = useState(1);
  const { data, error, loading, reload } = useApi("/contracts/transactions/", { params: { page } });
  if (error) return <div className="p-5"><ErrorState message={error} onRetry={reload} /></div>;
  if (loading) return <div className="p-5"><SkeletonRows rows={5} /></div>;
  if (!data.results.length) {
    return (
      <EmptyState title="No smart contract transactions recorded">
        Deploy the contracts and use the <Link to="/contracts" className="link">Smart Contracts</Link> dashboard to create on-chain records.
      </EmptyState>
    );
  }
  return (
    <>
      <div className="scroll-thin overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              <th className="px-5 py-2.5 font-medium">Ethereum tx</th>
              <th className="px-3 py-2.5 font-medium">Contract</th>
              <th className="px-3 py-2.5 font-medium">Function</th>
              <th className="px-3 py-2.5 font-medium">Ledger transaction</th>
              <th className="px-3 py-2.5 font-medium">Status</th>
              <th className="px-3 py-2.5 text-right font-medium">Block</th>
              <th className="px-5 py-2.5 text-right font-medium">Time</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((r) => (
              <tr key={r.tx_hash} className="border-b border-line/60 last:border-0">
                <td className="px-5 py-2.5 font-mono text-[13px]">{shortHash(r.tx_hash, 10, 4)}</td>
                <td className="px-3 py-2.5">{r.contract_name}</td>
                <td className="px-3 py-2.5 font-mono text-[13px]">{r.function}</td>
                <td className="px-3 py-2.5">{r.related_tx_id ? <Link className="link font-mono text-[13px]" to={`/transactions/${r.related_tx_id}`}>{shortHash(r.related_tx_hash, 8, 4)}</Link> : r.amount && r.contract_name === "MyCoin" ? `${fromBaseUnits(r.amount)} MYC token` : "—"}</td>
                <td className="px-3 py-2.5"><StatusBadge status={r.status} /></td>
                <td className="px-3 py-2.5 text-right tabular-nums">{r.block_number ?? "—"}</td>
                <td className="whitespace-nowrap px-5 py-2.5 text-right text-muted">{timeAgo(r.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination page={data.page} pages={data.pages} onChange={setPage} />
    </>
  );
}

export default function Explorer() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const q = params.get("q") || "";
  const [input, setInput] = useState(q);
  const [result, setResult] = useState(null);
  const [searchError, setSearchError] = useState("");
  const [searching, setSearching] = useState(false);
  const [tab, setTab] = useState("blocks");
  const chain = useApi("/explorer/chain/?limit=10", { interval: 10000 });
  const stats = useApi("/explorer/stats/", { interval: 10000 });

  useEffect(() => {
    setInput(q);
    setResult(null);
    setSearchError("");
    if (!q) return;
    setSearching(true);
    api
      .get("/explorer/search/", { params: { q } })
      .then(({ data }) => {
        if (data.type === "block") navigate(`/explorer/blocks/${data.block_index}`, { replace: true });
        else if (data.type === "transaction") navigate(`/transactions/${data.tx_id}`, { replace: true });
        else setResult(data);
      })
      .catch((err) => setSearchError(errorMessage(err)))
      .finally(() => setSearching(false));
  }, [q, navigate]);

  const s = stats.data;
  return (
    <>
      <PageHeader title="Blockchain explorer" description="Every block and transaction on the TrustChain simulation ledger." />
      <form
        className="mb-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setParams(input.trim() ? { q: input.trim() } : {});
        }}
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <input className="field h-11 pl-9" placeholder="Block number, block hash, transaction hash, transaction ID or MYC address" value={input} onChange={(e) => setInput(e.target.value)} aria-label="Search the explorer" />
        </div>
        <Button type="submit" size="lg" loading={searching}>Search</Button>
      </form>
      {searchError && <div className="mb-4"><ErrorState message={searchError} /></div>}
      {result?.type === "wallet" && <WalletResult wallet={result} />}

      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          ["Block height", s && `#${s.block_height}`],
          ["Transactions", s && formatNumber(s.total_transactions)],
          ["Pending", s && formatNumber(s.pending_transactions)],
          ["Circulating supply", s && `${formatAmount(s.circulating_supply)} MYC`],
        ].map(([label, value]) => (
          <div key={label} className="rounded-xl border border-line bg-panel px-4 py-3">
            <div className="text-xs text-muted">{label}</div>
            {stats.loading ? <Skeleton className="mt-1 h-6 w-20" /> : <div className="text-lg font-semibold tabular-nums">{value}</div>}
          </div>
        ))}
      </div>

      <Panel title="Chain view" description="Teal links mean each block's previous hash equals the hash of the block before it." className="mb-4">
        {chain.loading ? <Skeleton className="h-28 w-full" /> : chain.error ? <ErrorState message={chain.error} onRetry={chain.reload} /> : <ChainStrip blocks={chain.data} />}
      </Panel>

      <Panel padded={false} title={<Tabs value={tab} onChange={setTab} tabs={[{ value: "blocks", label: "Blocks" }, { value: "contracts", label: "Smart contract records" }]} />}>
        {tab === "blocks" ? <BlocksTable /> : <ContractRecords />}
      </Panel>
    </>
  );
}
