import { ArrowLeft, ChevronLeft, ChevronRight, ShieldCheck, ShieldX } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import ChainStrip from "../components/ChainStrip";
import TransactionTable from "../components/TransactionTable";
import { Button, DetailList, ErrorState, Hash, LinkButton, PageHeader, Panel, SkeletonRows } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount, formatDate, formatNumber } from "../lib/format";

export default function BlockDetails() {
  const { index } = useParams();
  const { data: b, error, loading, reload } = useApi(`/explorer/blocks/${index}/`);
  const prev = useApi(b && b.previous_index != null ? `/explorer/blocks/${b.previous_index}/` : null);
  const next = useApi(b && b.next_index != null ? `/explorer/blocks/${b.next_index}/` : null);
  const validation = useApi("/blockchain/validate/");

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading) return <SkeletonRows rows={10} />;

  const neighbours = [prev.data, b, next.data].filter(Boolean);
  const blockErrors = validation.data?.errors.filter((e) => e.block_index === b.index) || [];
  const valid = validation.data && !validation.data.invalid_blocks.includes(b.index);

  return (
    <>
      <Link to="/explorer" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-snow">
        <ArrowLeft className="h-4 w-4" /> Explorer
      </Link>
      <PageHeader
        title={b.index === 0 ? "Genesis block" : `Block #${b.index}`}
        description={`${b.confirmations} confirmation${b.confirmations === 1 ? "" : "s"}. Mined ${formatDate(b.timestamp)}.`}
        actions={
          <>
            {b.previous_index != null ? (
              <LinkButton to={`/explorer/blocks/${b.previous_index}`} variant="secondary" icon={ChevronLeft}>Previous</LinkButton>
            ) : (
              <Button variant="secondary" icon={ChevronLeft} disabled>Previous</Button>
            )}
            {b.next_index != null ? (
              <LinkButton to={`/explorer/blocks/${b.next_index}`} variant="secondary">
                Next <ChevronRight className="h-4 w-4" />
              </LinkButton>
            ) : (
              <Button variant="secondary" disabled>
                Next <ChevronRight className="h-4 w-4" />
              </Button>
            )}
          </>
        }
      />
      <Panel className="mb-4" description="This block between its neighbours. The previous hash must equal the hash of the block before it.">
        <ChainStrip blocks={neighbours} highlight={b.index} />
      </Panel>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Block header">
          <DetailList
            items={[
              ["Block index", b.index],
              ["Block hash", <Hash key="h" value={b.hash} full />],
              ["Previous hash", b.index === 0 ? <span key="p" className="font-mono text-[13px] text-muted">{b.previous_hash}</span> : <Hash key="p" value={b.previous_hash} full to={`/explorer/blocks/${b.index - 1}`} />],
              ["Merkle root", <Hash key="m" value={b.merkle_root} full />],
              ["Nonce", <span key="n" className="tabular-nums">{formatNumber(b.nonce)}</span>],
              ["Difficulty", `${b.difficulty} leading zero bits (hash ≤ target)`],
              ["Miner", b.miner_address === "GENESIS" ? "Genesis (no miner)" : <span key="mi" className="flex flex-col"><Hash value={b.miner_address} head={14} tail={10} to={`/explorer?q=${b.miner_address}`} /><span className="text-xs text-muted">@{b.miner_username}</span></span>],
              ["Timestamp", formatDate(b.timestamp)],
              ["Transactions", b.tx_count],
              ["Block size", `${formatNumber(b.size_bytes)} bytes`],
              ["Mining work", `${formatNumber(b.hash_attempts)} hashes in ${(b.mining_time_ms / 1000).toFixed(2)} s`],
              b.reward && ["Block reward", `${formatAmount(b.reward)} MYC`],
            ]}
          />
        </Panel>
        <Panel title="Integrity">
          {validation.loading ? (
            <SkeletonRows rows={2} />
          ) : validation.error ? (
            <ErrorState message={validation.error} />
          ) : (
            <>
              <div className="flex items-center gap-2.5">
                {valid ? <ShieldCheck className="h-6 w-6 text-teal" /> : <ShieldX className="h-6 w-6 text-rose" />}
                <span className={valid ? "text-teal" : "text-rose"}>{valid ? "This block passes every check" : "This block failed validation"}</span>
              </div>
              <p className="mt-3 text-sm text-muted">
                The hash was recomputed from the header, the Merkle root from the transactions, and every signature was verified against
                the sender's public key.
              </p>
              {blockErrors.length > 0 && (
                <ul className="mt-3 space-y-2 text-sm text-rose">
                  {blockErrors.map((e, i) => <li key={i}>{e.message}</li>)}
                </ul>
              )}
              <Link to="/validation" className="link mt-4 inline-block text-sm">Open the validation report</Link>
            </>
          )}
        </Panel>
      </div>
      <Panel className="mt-4" title="Transactions in this block" description="Position 0 is the coinbase reward." padded={false}>
        {b.transactions.length ? <TransactionTable transactions={b.transactions} showDirection={false} compact /> : <p className="p-5 text-sm text-muted">The genesis block has no transactions.</p>}
      </Panel>
    </>
  );
}
