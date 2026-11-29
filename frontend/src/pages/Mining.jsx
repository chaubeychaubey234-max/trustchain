import { AnimatePresence, motion } from "framer-motion";
import { Blocks, CheckCircle2, Coins, Gauge, Hash as HashIcon, Hourglass, Pickaxe, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage } from "../api/client";
import { Button, EmptyState, ErrorState, Hash, PageHeader, Pagination, Panel, SkeletonRows, Stat, Tabs } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount, formatNumber, shortHash, timeAgo } from "../lib/format";

const STAGES = [
  ["validating", "Validate pending transactions"],
  ["mining", "Search for a valid nonce"],
  ["committing", "Write block and update balances"],
  ["completed", "Block added"],
];

/** Colours the part of the hash that is compared with the target: teal when hash <= target. */
function HashLine({ hash, target, zeroDigits }) {
  if (!hash) return <span className="text-muted">waiting for first hash…</span>;
  const ok = hash <= target;
  const cut = zeroDigits + 1;
  return (
    <span className="break-all font-mono text-sm">
      <span className={ok ? "text-teal" : "text-rose"}>{hash.slice(0, cut)}</span>
      <span className="text-snow/70">{hash.slice(cut)}</span>
    </span>
  );
}

function MiningConsole({ status, onMined }) {
  // Only our own running job is shown and polled; another user's job is shown as a busy notice.
  const [job, setJob] = useState(status.active_job?.is_mine ? status.active_job : null);
  const [trail, setTrail] = useState([]);
  const [starting, setStarting] = useState(false);
  const timer = useRef(null);
  const difficulty = status.difficulty;
  const expected = status.expected_attempts;
  const zeroDigits = Math.floor(difficulty / 4);

  const poll = useCallback(
    (id) => {
      clearInterval(timer.current);
      timer.current = setInterval(async () => {
        try {
          const { data } = await api.get(`/mining/jobs/${id}/`);
          setJob(data);
          if (data.last_hash) setTrail((t) => (t[0] === data.last_hash ? t : [data.last_hash, ...t].slice(0, 6)));
          if (data.status === "completed" || data.status === "failed") {
            clearInterval(timer.current);
            if (data.status === "completed") {
              toast.success(`Block #${data.result.block_index} mined. +${formatAmount(data.result.reward)} MYC`);
              onMined();
            } else toast.error(data.error || "Mining failed");
          }
        } catch (err) {
          clearInterval(timer.current);
          setJob((j) => ({ ...j, status: "failed", error: errorMessage(err) }));
        }
      }, 120);
    },
    [onMined]
  );

  useEffect(() => {
    if (status.active_job?.is_mine) poll(status.active_job.id); // resume only our own job
    return () => clearInterval(timer.current);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setStarting(true);
    setTrail([]);
    try {
      const { data } = await api.post("/mining/mine/");
      setJob(data);
      poll(data.id);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setStarting(false);
    }
  }

  const running = job && !["completed", "failed"].includes(job.status);
  const othersJob = !running && status.active_job && !status.active_job.is_mine ? status.active_job : null;
  const stageIndex = job ? STAGES.findIndex(([key]) => key === job.status) : -1;
  const progress = job ? Math.min(100, (job.current_nonce / expected) * 100) : 0;

  return (
    <Panel
      title="Proof-of-Work miner"
      description={`Find a nonce whose SHA-256 block hash, read as a number, is at or below the target (${difficulty} leading zero bits). On average that takes ${formatNumber(expected)} attempts.`}
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div>
          <div className="flex items-end gap-6">
            <div>
              <div className="text-sm text-muted">Nonce</div>
              <div className="font-mono text-4xl font-medium tabular-nums sm:text-5xl">{formatNumber(job?.current_nonce ?? 0)}</div>
            </div>
            <div className="pb-1.5 text-sm">
              <div className="text-muted">Hash rate</div>
              <div className="tabular-nums">{job?.hash_rate ? `${formatNumber(job.hash_rate)} H/s` : "—"}</div>
            </div>
            <div className="pb-1.5 text-sm">
              <div className="text-muted">Elapsed</div>
              <div className="tabular-nums">{job ? `${job.elapsed}s` : "—"}</div>
            </div>
          </div>

          <div className="mt-5">
            <div className="mb-1.5 flex justify-between text-xs text-muted">
              <span>Attempts vs. expected work</span>
              <span className="tabular-nums">{job ? `${progress.toFixed(0)}%` : "0%"}</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-deep">
              <motion.div
                className={`h-full rounded-full ${job?.status === "completed" ? "bg-teal" : job?.status === "failed" ? "bg-rose" : "bg-violet"}`}
                animate={{ width: `${job?.status === "completed" ? 100 : progress}%` }}
                transition={{ ease: "linear", duration: 0.15 }}
              />
            </div>
            <p className="mt-1.5 text-xs text-muted">Each attempt has the same chance, so a block can be found early or late.</p>
          </div>

          <div className="mt-5 rounded-xl border border-line bg-deep p-4">
            <div className="mb-2 flex items-center gap-2 text-xs text-muted">
              <HashIcon className="h-3.5 w-3.5" /> Latest hashes tried. Target: <span className="font-mono text-teal">{status.target.slice(0, zeroDigits + 4)}…</span>
            </div>
            <ul className="space-y-1">
              {(trail.length ? trail : [null]).map((h, i) => (
                <motion.li
                  key={h || "empty"}
                  initial={{ opacity: 0, y: -6 }}
                  animate={{ opacity: 1 - i * 0.15, y: 0 }}
                  transition={{ duration: 0.15 }}
                >
                  <HashLine hash={h} target={status.target} zeroDigits={zeroDigits} />
                </motion.li>
              ))}
            </ul>
          </div>
        </div>

        <div className="flex flex-col">
          <ol className="space-y-3">
            {STAGES.map(([key, label], i) => {
              const done = job && (stageIndex > i || job.status === "completed");
              const active = running && stageIndex === i;
              return (
                <li key={key} className="flex items-center gap-2.5 text-sm">
                  <span
                    className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${
                      done ? "bg-teal/20 text-teal" : active ? "bg-violet/25 text-violet-soft" : "bg-line text-muted"
                    }`}
                  >
                    {done ? "✓" : i + 1}
                  </span>
                  <span className={done || active ? "text-snow" : "text-muted"}>{label}</span>
                  {active && <span className="ml-auto h-1.5 w-1.5 animate-ping rounded-full bg-violet" />}
                </li>
              );
            })}
          </ol>
          <Button size="lg" icon={Pickaxe} className="mt-6 w-full" onClick={start} loading={starting || running} disabled={Boolean(othersJob)}>
            {running ? "Mining…" : othersJob ? "Another miner is busy" : "Mine block"}
          </Button>
          {othersJob && (
            <p className="mt-2 text-center text-xs text-amber">
              {shortHash(othersJob.miner_address, 9, 4)} is mining the next block. The button unlocks when it finishes.
            </p>
          )}
          <p className="mt-2 text-center text-xs text-muted">
            Includes up to {status.max_transactions_per_block} pending transactions. Reward: {formatAmount(status.block_reward)} MYC.
          </p>
        </div>
      </div>

      <AnimatePresence>
        {job?.status === "completed" && job.result && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
            <div className="mt-6 rounded-xl border border-teal/40 bg-teal/5 p-4">
              <div className="flex items-center gap-2 text-teal">
                <CheckCircle2 className="h-5 w-5" /> Block #{job.result.block_index} added to the chain
              </div>
              <div className="mt-3 grid grid-cols-1 gap-3 text-sm sm:grid-cols-4">
                <div><div className="text-muted">Winning nonce</div><div className="tabular-nums">{formatNumber(job.result.nonce)}</div></div>
                <div><div className="text-muted">Attempts</div><div className="tabular-nums">{formatNumber(job.result.attempts)}</div></div>
                <div><div className="text-muted">Transactions</div><div>{job.result.transactions_included} confirmed{job.result.transactions_failed.length ? `, ${job.result.transactions_failed.length} rejected` : ""}</div></div>
                <div><div className="text-muted">Reward</div><div className="text-violet-soft">+{formatAmount(job.result.reward)} MYC</div></div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
                <Hash value={job.result.block_hash} head={16} tail={10} />
                <Link to={`/explorer/blocks/${job.result.block_index}`} className="link">Open block</Link>
              </div>
            </div>
          </motion.div>
        )}
        {job?.status === "failed" && (
          <div className="mt-6 flex items-center gap-2 rounded-xl border border-rose/40 bg-rose/5 p-4 text-sm text-rose">
            <XCircle className="h-5 w-5" /> {job.error}
          </div>
        )}
      </AnimatePresence>
    </Panel>
  );
}

export default function Mining() {
  const status = useApi("/mining/status/", { interval: 5000 });
  const pending = useApi("/transactions/pending/", { interval: 5000 });
  const [scope, setScope] = useState("all");
  const [page, setPage] = useState(1);
  const history = useApi("/mining/history/", { params: { scope: scope === "mine" ? "mine" : undefined, page } });

  const refreshAll = useCallback(() => {
    status.reload(true);
    pending.reload(true);
    history.reload(true);
  }, [status, pending, history]);

  if (status.error) return <ErrorState message={status.error} onRetry={status.reload} />;
  const s = status.data;
  return (
    <>
      <PageHeader title="Mining" description="Mining runs real Proof-of-Work on the Python ledger. The block reward is how new MyCoin enters circulation." />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Difficulty" icon={Gauge} value={s ? `${s.difficulty} bits` : "—"} hint="leading zero bits" loading={status.loading} />
        <Stat label="Pending transactions" icon={Hourglass} tone="amber" value={s?.pending_transactions} loading={status.loading} />
        <Stat label="Block height" icon={Blocks} value={s ? `#${s.block_height}` : "—"} loading={status.loading} />
        <Stat label="Block reward" icon={Coins} tone="violet" value={s ? `${formatAmount(s.block_reward)}` : "—"} hint="MYC per block" loading={status.loading} />
        <Stat label="Blocks mined by you" icon={Pickaxe} value={s?.blocks_mined_by_me} hint={s && `of ${s.total_blocks - 1} mined in total`} loading={status.loading} />
        <Stat label="Your rewards" icon={Coins} tone="teal" value={s ? formatAmount(s.my_total_rewards) : "—"} hint="MYC" loading={status.loading} />
      </div>

      <div className="mt-4">{status.loading ? <Panel><SkeletonRows rows={5} /></Panel> : <MiningConsole status={s} onMined={refreshAll} />}</div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel title="Pending pool" description="Transactions waiting for the next block, oldest first" padded={false}>
          {pending.loading ? (
            <div className="p-5"><SkeletonRows rows={3} /></div>
          ) : pending.data?.results.length ? (
            <ul className="divide-y divide-line">
              {pending.data.results.map((tx) => (
                <li key={tx.tx_id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <div className="min-w-0">
                    <Link to={`/transactions/${tx.tx_id}`} className="font-mono text-[13px] text-violet-soft hover:underline">{shortHash(tx.tx_hash, 10, 6)}</Link>
                    <div className="truncate text-xs text-muted">@{tx.sender_username} to @{tx.receiver_username}, {timeAgo(tx.timestamp)}</div>
                  </div>
                  <span className="shrink-0 tabular-nums">{formatAmount(tx.amount, { decimals: 8 })} MYC</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="The pending pool is empty">You can still mine: the block will contain only your reward.</EmptyState>
          )}
        </Panel>
        <Panel title="Latest mined block">
          {status.loading ? (
            <SkeletonRows rows={4} />
          ) : (
            <dl className="space-y-2.5 text-sm">
              <div className="flex justify-between gap-3"><dt className="text-muted">Block</dt><dd><Link className="link" to={`/explorer/blocks/${s.latest_block.index}`}>#{s.latest_block.index}</Link></dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Hash</dt><dd><Hash value={s.latest_block.hash} /></dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Miner</dt><dd><Hash value={s.latest_block.miner_address} copy={false} /></dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Nonce</dt><dd className="tabular-nums">{formatNumber(s.latest_block.nonce)}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Transactions</dt><dd>{s.latest_block.tx_count}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Mining time</dt><dd className="tabular-nums">{(s.latest_block.mining_time_ms / 1000).toFixed(2)} s for {formatNumber(s.latest_block.hash_attempts)} hashes</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Mined</dt><dd>{timeAgo(s.latest_block.timestamp)}</dd></div>
            </dl>
          )}
        </Panel>
      </div>

      <Panel
        className="mt-4"
        title="Mining history"
        padded={false}
        action={<Tabs value={scope} onChange={(v) => { setScope(v); setPage(1); }} tabs={[{ value: "all", label: "All miners" }, { value: "mine", label: "Mine" }]} />}
      >
        {history.loading ? (
          <div className="p-5"><SkeletonRows rows={4} /></div>
        ) : history.data?.results.length ? (
          <>
            <div className="scroll-thin overflow-x-auto">
              <table className="w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs text-muted">
                    <th className="px-5 py-2.5 font-medium">Block</th>
                    <th className="px-3 py-2.5 font-medium">Miner</th>
                    <th className="px-3 py-2.5 font-medium">Hash</th>
                    <th className="px-3 py-2.5 text-right font-medium">Nonce</th>
                    <th className="px-3 py-2.5 text-right font-medium">Time</th>
                    <th className="px-3 py-2.5 text-right font-medium">Txs</th>
                    <th className="px-5 py-2.5 text-right font-medium">Reward</th>
                  </tr>
                </thead>
                <tbody>
                  {history.data.results.map((r) => (
                    <tr key={r.block_index} className="border-b border-line/60 last:border-0">
                      <td className="px-5 py-2.5"><Link className="link" to={`/explorer/blocks/${r.block_index}`}>#{r.block_index}</Link></td>
                      <td className="px-3 py-2.5">@{r.miner_username}</td>
                      <td className="px-3 py-2.5 font-mono text-[13px] text-muted">{shortHash(r.block_hash, 10, 4)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{formatNumber(r.nonce)}</td>
                      <td className="px-3 py-2.5 text-right tabular-nums">{(r.mining_time_ms / 1000).toFixed(2)}s</td>
                      <td className="px-3 py-2.5 text-right">{r.tx_count}</td>
                      <td className="px-5 py-2.5 text-right text-violet-soft">+{formatAmount(r.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={history.data.page} pages={history.data.pages} onChange={setPage} />
          </>
        ) : (
          <EmptyState title="No blocks mined yet">Press Mine block to create the first block after genesis.</EmptyState>
        )}
      </Panel>
    </>
  );
}

