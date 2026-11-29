import { motion } from "framer-motion";
import { CheckCircle2, FlaskConical, Play, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import api, { errorMessage } from "../api/client";
import ChainStrip from "../components/ChainStrip";
import { Button, EmptyState, ErrorState, Field, Notice, PageHeader, Panel, SkeletonRows, Toggle, LinkButton } from "../components/ui";
import { formatDate, formatNumber } from "../lib/format";

function ValidationReport({ report }) {
  return (
    <>
      <div className={`flex flex-wrap items-center gap-4 rounded-xl border p-4 ${report.valid ? "border-teal/40 bg-teal/5" : "border-rose/40 bg-rose/5"}`}>
        {report.valid ? <ShieldCheck className="h-8 w-8 text-teal" /> : <ShieldX className="h-8 w-8 text-rose" />}
        <div className="flex-1">
          <div className={`text-lg font-semibold ${report.valid ? "text-teal" : "text-rose"}`}>{report.valid ? "Chain status: valid" : "Chain status: invalid"}</div>
          <div className="text-sm text-muted">
            {formatNumber(report.blocks_checked)} blocks and {formatNumber(report.transactions_checked)} transactions checked in {report.duration_ms} ms
            {report.validated_at ? `, ${formatDate(report.validated_at)}` : ""}
          </div>
        </div>
        {!report.valid && report.first_invalid_block != null && (
          <div className="text-right">
            <div className="text-xs text-muted">First invalid block</div>
            <div className="text-2xl font-semibold text-rose">#{report.first_invalid_block}</div>
          </div>
        )}
      </div>
      <ul className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {report.checks.map((c) => (
          <li key={c.key} className="flex items-center gap-2.5 rounded-lg border border-line bg-deep px-3 py-2.5 text-sm">
            {c.passed ? <CheckCircle2 className="h-4 w-4 text-teal" /> : <XCircle className="h-4 w-4 text-rose" />}
            <span className="flex-1">{c.label}</span>
            {!c.passed && <span className="text-xs text-rose">{c.failures} issue{c.failures > 1 ? "s" : ""}</span>}
          </li>
        ))}
      </ul>
      {report.errors.length > 0 && (
        <div className="scroll-thin mt-4 overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="px-4 py-2 font-medium">Block</th>
                <th className="px-3 py-2 font-medium">Check</th>
                <th className="px-3 py-2 font-medium">Validation error</th>
                <th className="px-4 py-2 font-medium">Expected / actual</th>
              </tr>
            </thead>
            <tbody>
              {report.errors.map((e, i) => (
                <tr key={i} className="border-b border-line/60 align-top last:border-0">
                  <td className="px-4 py-2.5 text-rose">{e.block_index != null ? `#${e.block_index}` : "—"}</td>
                  <td className="px-3 py-2.5 whitespace-nowrap">{e.check_label}</td>
                  <td className="px-3 py-2.5">{e.message}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">
                    {e.expected != null && <div className="break-all text-teal">{e.expected}</div>}
                    {e.actual != null && <div className="break-all text-rose">{e.actual}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function TamperDemo() {
  const [options, setOptions] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState({ block_index: "", field: "amount", tx_position: "", value: "", remine: false });
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .get("/blockchain/tamper-demo/")
      .then(({ data }) => {
        setOptions(data);
        if (data.blocks.length) {
          const block = data.blocks.find((b) => b.transactions.some((t) => t.kind === "transfer")) || data.blocks[0];
          const tx = block.transactions.findIndex((t) => t.kind === "transfer");
          setForm((f) => ({ ...f, block_index: String(block.index), tx_position: String(Math.max(tx, 0)) }));
        }
      })
      .catch((err) => setLoadError(errorMessage(err)));
  useEffect(() => {
    load();
  }, []);

  const block = useMemo(() => options?.blocks.find((b) => String(b.index) === form.block_index), [options, form.block_index]);
  const tx = block?.transactions[Number(form.tx_position)];
  const current = form.field === "nonce" ? block?.nonce : tx?.[form.field];

  async function run(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = {
        block_index: Number(form.block_index),
        field: form.field,
        value: form.value,
        remine: form.remine,
        tx_position: form.field === "nonce" ? null : Number(form.tx_position),
      };
      const { data } = await api.post("/blockchain/tamper-demo/", payload);
      setResult(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <ErrorState message={loadError} onRetry={load} />;
  if (!options) return <SkeletonRows rows={4} />;
  if (!options.blocks.length) {
    return (
      <EmptyState icon={FlaskConical} title="Mine a block first" action={<LinkButton to="/mining" size="sm">Go to mining</LinkButton>}>
        The demonstration edits a mined block, so the chain needs at least one block after genesis.
      </EmptyState>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
      <form onSubmit={run} className="space-y-4">
        <Field label="Block to modify" htmlFor="t-block">
          <select id="t-block" className="field" value={form.block_index} onChange={(e) => setForm({ ...form, block_index: e.target.value, tx_position: "0", value: "" })}>
            {options.blocks.map((b) => (
              <option key={b.index} value={b.index}>
                Block #{b.index} ({b.transactions.length} tx)
              </option>
            ))}
          </select>
        </Field>
        <Field label="What to change" htmlFor="t-field">
          <select id="t-field" className="field" value={form.field} onChange={(e) => setForm({ ...form, field: e.target.value, value: "" })}>
            {Object.entries(options.fields).map(([key, label]) => (
              <option key={key} value={key}>{label}</option>
            ))}
          </select>
        </Field>
        {form.field !== "nonce" && block && (
          <Field label="Transaction" htmlFor="t-tx">
            <select id="t-tx" className="field" value={form.tx_position} onChange={(e) => setForm({ ...form, tx_position: e.target.value })}>
              {block.transactions.map((t) => (
                <option key={t.position} value={t.position}>
                  #{t.position} {t.kind === "reward" ? "reward" : "transfer"} of {t.amount} MYC
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="New value" htmlFor="t-value" hint={current !== undefined ? `Current value: ${current || "(empty)"}` : undefined}>
          <input id="t-value" className="field" required value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} placeholder={form.field === "amount" ? "e.g. 9999" : form.field === "nonce" ? "e.g. 42" : ""} />
        </Field>
        <Toggle
          checked={form.remine}
          onChange={(remine) => setForm({ ...form, remine })}
          label="Attacker re-mines the edited block"
          description="Redo Proof-of-Work for that block so its own hash looks valid again."
        />
        {error && <ErrorState message={error} />}
        <Button type="submit" icon={Play} loading={busy} className="w-full">
          Run tamper test
        </Button>
        <p className="text-xs text-muted">Runs on an isolated in-memory copy. The real ledger in the database is never changed.</p>
      </form>

      <div>
        {!result ? (
          <EmptyState icon={FlaskConical} title="Choose a change and run the test">
            You will see which block breaks, the validation error, and the expected hash next to the recomputed one.
          </EmptyState>
        ) : (
          <motion.div key={JSON.stringify(result.modification)} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
            <Notice tone="success" icon={ShieldCheck}>
              Isolated copy: database modified = <strong>{String(result.database_modified)}</strong>. Original chain status:{" "}
              <strong className="text-teal">{result.original.status}</strong>.
            </Notice>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-line bg-deep p-3">
                <div className="text-xs text-muted">Chain status</div>
                <div className={`text-lg font-semibold ${result.chain_status === "valid" ? "text-teal" : "text-rose"}`}>{result.chain_status}</div>
              </div>
              <div className="rounded-xl border border-line bg-deep p-3">
                <div className="text-xs text-muted">Invalid block number</div>
                <div className="text-lg font-semibold text-rose">{result.invalid_block != null ? `#${result.invalid_block}` : "—"}</div>
              </div>
              <div className="rounded-xl border border-line bg-deep p-3">
                <div className="text-xs text-muted">Change made</div>
                <div className="truncate text-sm">
                  {result.modification.field}: <span className="text-muted line-through">{result.modification.before}</span> → <span className="text-violet-soft">{result.modification.after}</span>
                </div>
              </div>
            </div>
            <div className="rounded-xl border border-rose/40 bg-rose/5 p-4">
              <div className="text-xs text-muted">Validation error</div>
              <div className="mt-0.5 text-sm">{result.validation_error}</div>
              {result.expected_hash && (
                <dl className="mt-3 space-y-2 font-mono text-xs">
                  <div>
                    <dt className="font-sans text-muted">Expected hash (as recorded in the chain)</dt>
                    <dd className="break-all text-teal">{result.expected_hash}</dd>
                  </div>
                  <div>
                    <dt className="font-sans text-muted">Actual hash (recomputed from the modified data)</dt>
                    <dd className="break-all text-rose">{result.actual_hash}</dd>
                  </div>
                </dl>
              )}
            </div>
            {result.modification.remined && (
              <p className="text-sm text-muted">
                Re-mining block #{result.modification.block_index} took {formatNumber(result.modification.remine_attempts)} hashes. Its own hash is now
                valid, but block #{result.modification.block_index + 1} still stores the old hash, so the break moves forward. An attacker would have to
                re-mine every later block faster than the honest network.
              </p>
            )}
            <ChainStrip blocks={result.chain} linkTo={false} />
            <details className="rounded-lg border border-line bg-deep">
              <summary className="cursor-pointer px-3 py-2 text-sm text-muted hover:text-snow">All {result.tampered.errors.length} validation errors</summary>
              <div className="border-t border-line p-3">
                <ValidationReport report={result.tampered} />
              </div>
            </details>
          </motion.div>
        )}
      </div>
    </div>
  );
}

export default function Validation() {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  async function validate() {
    setRunning(true);
    setError("");
    try {
      const { data } = await api.get("/blockchain/validate/");
      setReport(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunning(false);
    }
  }
  useEffect(() => {
    validate();
  }, []);

  return (
    <>
      <PageHeader
        title="Blockchain validation"
        description="Recomputes every hash, link, Proof-of-Work target, signature, duplicate check and balance from scratch."
        actions={<Button icon={ShieldCheck} onClick={validate} loading={running}>Validate chain</Button>}
      />
      <Panel title="Integrity report">
        {error ? <ErrorState message={error} onRetry={validate} /> : report ? <ValidationReport report={report} /> : <SkeletonRows rows={4} />}
      </Panel>
      <Panel className="mt-4" title="Tamper detection" description="Change an old block in a safe copy of the chain and watch validation catch it.">
        <TamperDemo />
      </Panel>
    </>
  );
}
