import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import TransactionTable from "../components/TransactionTable";
import { EmptyState, ErrorState, PageHeader, Pagination, Panel, SkeletonRows, Tabs, LinkButton } from "../components/ui";
import useApi from "../hooks/useApi";

export default function Transactions() {
  const [direction, setDirection] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [direction, status, query]);
  const { data, error, loading, reload } = useApi("/transactions/", {
    params: { direction: direction || undefined, status: status || undefined, search: query || undefined, page },
    interval: 15000,
  });

  return (
    <>
      <PageHeader title="Transaction history" description="Every transfer and block reward involving your wallet." actions={<LinkButton to="/send">Send MyCoin</LinkButton>} />
      <Panel padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <Tabs
            value={direction}
            onChange={setDirection}
            tabs={[
              { value: "", label: "All" },
              { value: "sent", label: "Sent" },
              { value: "received", label: "Received" },
              { value: "mined", label: "Rewards" },
            ]}
          />
          <select className="field h-9 w-auto py-0" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="">Any status</option>
            <option value="pending">Pending</option>
            <option value="confirmed">Confirmed</option>
            <option value="failed">Failed</option>
          </select>
          <form
            className="relative ml-auto w-full sm:w-72"
            onSubmit={(e) => {
              e.preventDefault();
              setQuery(search.trim());
            }}
          >
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input className="field h-9 py-0 pl-9" placeholder="Hash, address or note" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search transactions" />
          </form>
        </div>
        {error ? (
          <div className="p-5"><ErrorState message={error} onRetry={reload} /></div>
        ) : loading ? (
          <div className="p-5"><SkeletonRows rows={6} /></div>
        ) : data.results.length ? (
          <>
            <TransactionTable transactions={data.results} />
            <Pagination page={data.page} pages={data.pages} onChange={setPage} />
          </>
        ) : (
          <EmptyState title={direction || status || query ? "No transactions match these filters" : "No transactions yet"}>
            {direction || status || query ? "Clear the filters to see your full history." : "Mine a block to earn MyCoin, then send some to another wallet."}
          </EmptyState>
        )}
      </Panel>
    </>
  );
}
