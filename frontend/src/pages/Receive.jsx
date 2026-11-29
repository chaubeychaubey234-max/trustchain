import { QRCodeSVG } from "qrcode.react";
import { Clock } from "lucide-react";
import { Link } from "react-router-dom";
import TransactionTable from "../components/TransactionTable";
import { CopyButton, EmptyState, ErrorState, Notice, PageHeader, Panel, Skeleton, SkeletonRows } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount } from "../lib/format";

export default function Receive() {
  const { data: w, error, loading, reload } = useApi("/wallet/", { interval: 8000 });
  const received = useApi("/transactions/?direction=received&page_size=8", { interval: 8000 });

  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="Receive MyCoin" description="Share your address. Anyone with a TrustChain wallet can send MyCoin to it." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Panel>
          <div className="flex flex-col items-center text-center">
            {loading ? (
              <Skeleton className="h-52 w-52" />
            ) : (
              <div className="rounded-2xl bg-snow p-4">
                <QRCodeSVG value={w.address} size={184} bgColor="#F5F7FA" fgColor="#0B1020" level="M" />
              </div>
            )}
            <div className="mt-5 w-full">
              <div className="text-sm text-muted">Your MyCoin address</div>
              {loading ? (
                <Skeleton className="mx-auto mt-2 h-5 w-full" />
              ) : (
                <div className="mt-2 flex items-start justify-center gap-2 rounded-lg border border-line bg-deep px-3 py-2.5">
                  <span className="break-all font-mono text-[13px]">{w.address}</span>
                  <CopyButton value={w.address} label="Copy address" />
                </div>
              )}
            </div>
            {!loading && (
              <div className="mt-4 grid w-full grid-cols-2 gap-3 text-left text-sm">
                <div className="rounded-lg border border-line bg-deep p-3">
                  <div className="text-muted">Confirmed balance</div>
                  <div className="mt-0.5 font-medium tabular-nums">{formatAmount(w.confirmed_balance, { decimals: 8 })} MYC</div>
                </div>
                <div className="rounded-lg border border-line bg-deep p-3">
                  <div className="flex items-center gap-1 text-muted"><Clock className="h-3.5 w-3.5" /> Incoming, pending</div>
                  <div className="mt-0.5 font-medium tabular-nums text-amber">{formatAmount(w.pending_incoming, { decimals: 8 })} MYC</div>
                </div>
              </div>
            )}
          </div>
          <Notice tone="warning" className="mt-5">
            Only send MyCoin from the TrustChain simulation ledger to this address. It cannot receive Ethereum or ERC-20 tokens.
          </Notice>
        </Panel>
        <Panel title="Received transfers" description="Refreshes automatically" padded={false}>
          {received.loading ? (
            <div className="p-5"><SkeletonRows rows={4} /></div>
          ) : received.data?.results.length ? (
            <TransactionTable transactions={received.data.results} compact />
          ) : (
            <EmptyState title="Nothing received yet">
              Copy your address and send it to a friend, or register a second account to test a transfer. Incoming transfers show as pending until the next block is <Link to="/mining" className="link">mined</Link>.
            </EmptyState>
          )}
        </Panel>
      </div>
    </>
  );
}
