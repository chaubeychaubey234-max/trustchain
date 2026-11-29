import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorState, Hash, PageHeader, Pagination, Panel, SkeletonRows, StatusBadge, Tabs } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatDate, formatNumber, fromBaseUnits } from "../lib/format";

export default function ContractHistory() {
  const [scope, setScope] = useState("mine");
  const [contract, setContract] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [scope, contract, status]);
  const { data, error, loading, reload } = useApi("/contracts/transactions/", {
    params: { scope: scope === "mine" ? "mine" : undefined, contract: contract || undefined, status: status || undefined, page },
    interval: 10000,
  });

  return (
    <>
      <PageHeader title="Smart contract transaction history" description="Ethereum transactions sent to the MyCoin and TransactionRegistry contracts. Status comes from each transaction receipt." />
      <Panel padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <Tabs value={scope} onChange={setScope} tabs={[{ value: "mine", label: "Mine" }, { value: "all", label: "Everyone" }]} />
          <select className="field h-9 w-auto py-0" value={contract} onChange={(e) => setContract(e.target.value)} aria-label="Filter by contract">
            <option value="">All contracts</option>
            <option value="MyCoin">MyCoin</option>
            <option value="TransactionRegistry">TransactionRegistry</option>
          </select>
          <select className="field h-9 w-auto py-0" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="">Any status</option>
            <option value="pending">Pending</option>
            <option value="confirmed">Confirmed</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        {error ? (
          <div className="p-5"><ErrorState message={error} onRetry={reload} /></div>
        ) : loading ? (
          <div className="p-5"><SkeletonRows rows={6} /></div>
        ) : data.results.length ? (
          <>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[900px] text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs text-muted">
                    <th className="px-5 py-2.5 font-medium">Transaction hash</th>
                    <th className="px-3 py-2.5 font-medium">Function</th>
                    <th className="px-3 py-2.5 font-medium">Origin</th>
                    <th className="px-3 py-2.5 font-medium">From</th>
                    <th className="px-3 py-2.5 font-medium">To</th>
                    <th className="px-3 py-2.5 font-medium">Value</th>
                    <th className="px-3 py-2.5 font-medium">Status</th>
                    <th className="px-3 py-2.5 text-right font-medium">Block</th>
                    <th className="px-5 py-2.5 text-right font-medium">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((r) => (
                    <tr key={r.tx_hash} className="border-b border-line/60 align-top last:border-0">
                      <td className="px-5 py-2.5"><Hash value={r.tx_hash} head={10} tail={4} /></td>
                      <td className="px-3 py-2.5">
                        <div className="font-mono text-[13px]">{r.function}</div>
                        <div className="text-xs text-muted">{r.contract_name}</div>
                      </td>
                      <td className="px-3 py-2.5 text-muted">{r.origin === "metamask" ? "MetaMask" : "Backend"}</td>
                      <td className="px-3 py-2.5"><Hash value={r.from_address} head={6} tail={4} copy={false} /></td>
                      <td className="px-3 py-2.5"><Hash value={r.to_address} head={6} tail={4} copy={false} /></td>
                      <td className="px-3 py-2.5">
                        {r.related_tx_id ? (
                          <Link className="link" to={`/transactions/${r.related_tx_id}`}>Ledger tx</Link>
                        ) : r.contract_name === "MyCoin" && r.amount ? (
                          `${fromBaseUnits(r.amount)} MYC`
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={r.status} />
                        {r.error && <div className="mt-1 max-w-[180px] text-xs text-rose">{r.error}</div>}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {r.block_number ?? "—"}
                        {r.gas_used && <div className="text-xs text-muted">{formatNumber(r.gas_used)} gas</div>}
                      </td>
                      <td className="whitespace-nowrap px-5 py-2.5 text-right text-muted">{formatDate(r.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={data.page} pages={data.pages} onChange={setPage} />
          </>
        ) : (
          <EmptyState title="No contract transactions found">
            Use the <Link to="/contracts" className="link">Smart contracts</Link> dashboard to request test tokens, transfer tokens with MetaMask, or anchor a ledger transaction.
          </EmptyState>
        )}
      </Panel>
    </>
  );
}
