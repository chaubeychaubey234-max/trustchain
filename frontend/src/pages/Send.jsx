import { motion } from "framer-motion";
import { CheckCircle2, Loader2, PenLine, ShieldCheck, UserCheck, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage, fieldErrors } from "../api/client";
import { Button, DetailList, ErrorState, Field, Hash, Notice, PageHeader, Panel, LinkButton } from "../components/ui";
import useApi from "../hooks/useApi";
import { formatAmount } from "../lib/format";

const ADDRESS_RE = /^MYC[0-9a-f]{40}$/;

function newReference() {
  return crypto.randomUUID ? crypto.randomUUID() : "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) => (c ^ (Math.random() * 16) >> (c / 4)).toString(16));
}

function ReceiverCheck({ address }) {
  const [state, setState] = useState({ status: "idle" });
  useEffect(() => {
    if (!address) return setState({ status: "idle" });
    if (!ADDRESS_RE.test(address)) return setState({ status: "invalid" });
    let alive = true;
    setState({ status: "checking" });
    const t = setTimeout(async () => {
      try {
        const { data } = await api.get(`/wallet/lookup/${address}/`);
        if (alive) setState({ status: data.is_self ? "self" : "ok", data });
      } catch (err) {
        if (alive) setState({ status: err.response?.status === 404 ? "missing" : "error" });
      }
    }, 300);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [address]);
  const msg = {
    invalid: [XCircle, "text-rose", "Address must be MYC followed by 40 lowercase hex characters."],
    checking: [Loader2, "text-muted animate-spin", "Checking wallet…"],
    ok: [UserCheck, "text-teal", `Registered wallet of @${state.data?.username}`],
    self: [XCircle, "text-rose", "This is your own wallet."],
    missing: [XCircle, "text-rose", "No registered wallet has this address."],
    error: [XCircle, "text-amber", "Could not check this address right now."],
  }[state.status];
  if (!msg) return null;
  const [Icon, tone, text] = msg;
  return (
    <p className="mt-1.5 flex items-center gap-1.5 text-xs">
      <Icon className={`h-3.5 w-3.5 ${tone}`} />
      <span className={tone.replace("animate-spin", "")}>{text}</span>
    </p>
  );
}

export default function Send() {
  const [params] = useSearchParams();
  const wallet = useApi("/wallet/");
  const [form, setForm] = useState({ receiver_address: params.get("to") || "", amount: "", note: "" });
  const [errors, setErrors] = useState({});
  const [step, setStep] = useState("edit"); // edit | review | done
  const [review, setReview] = useState(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const reference = useRef(null);

  async function toReview(e) {
    e.preventDefault();
    setErrors({});
    setError("");
    setBusy(true);
    try {
      const { data } = await api.post("/transactions/preview/", form);
      if (!data.sufficient_balance) {
        setErrors({ amount: `Not enough available balance. You can send up to ${formatAmount(data.available_balance, { decimals: 8 })} MYC.` });
        return;
      }
      setReview(data);
      reference.current = newReference(); // one idempotency key per reviewed transaction
      setStep("review");
    } catch (err) {
      const fields = fieldErrors(err);
      setErrors(fields);
      if (!Object.keys(fields).length) setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function signAndSend(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const { data } = await api.post("/transactions/", { ...form, password, client_reference: reference.current });
      setResult(data);
      setStep("done");
      setPassword("");
      toast.success("Transaction signed and added to the pending pool");
      wallet.reload(true);
    } catch (err) {
      const code = err.response?.data?.code;
      if (code === "duplicate_transaction") {
        setResult({ tx_id: err.response.data.errors?.tx_id, tx_hash: err.response.data.errors?.tx_hash, duplicate: true });
        setStep("done");
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setForm({ receiver_address: "", amount: "", note: "" });
    setReview(null);
    setResult(null);
    setStep("edit");
  }

  const available = wallet.data?.available_balance;

  return (
    <>
      <PageHeader title="Send MyCoin" description="Transfers are signed with your private key and confirmed when the next block is mined." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div>
          {step === "edit" && (
            <Panel title="Transfer details">
              <form onSubmit={toReview} className="space-y-5">
                {error && <ErrorState message={error} />}
                <Field label="Receiver address" htmlFor="receiver" error={errors.receiver_address}>
                  <input
                    id="receiver"
                    className={`field font-mono text-[13px] ${errors.receiver_address ? "field-error" : ""}`}
                    placeholder="MYC…"
                    value={form.receiver_address}
                    onChange={(e) => setForm({ ...form, receiver_address: e.target.value.trim() })}
                    autoComplete="off"
                    spellCheck="false"
                    required
                  />
                  {!errors.receiver_address && <ReceiverCheck address={form.receiver_address} />}
                </Field>
                <Field label="Amount" htmlFor="amount" error={errors.amount} hint={available !== undefined ? `Available: ${formatAmount(available, { decimals: 8 })} MYC` : undefined}>
                  <div className="relative">
                    <input
                      id="amount"
                      inputMode="decimal"
                      className={`field pr-24 tabular-nums ${errors.amount ? "field-error" : ""}`}
                      placeholder="0.00"
                      value={form.amount}
                      onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/[^0-9.]/g, "") })}
                      required
                    />
                    <div className="absolute inset-y-0 right-2 flex items-center gap-1">
                      {available && Number(available) > 0 && (
                        <button type="button" className="rounded px-1.5 py-0.5 text-xs text-violet-soft hover:bg-line" onClick={() => setForm({ ...form, amount: available })}>
                          Max
                        </button>
                      )}
                      <span className="text-sm text-muted">MYC</span>
                    </div>
                  </div>
                </Field>
                <Field label="Note" htmlFor="note" error={errors.note} hint={`Optional. Notes are stored on the public ledger. ${form.note.length}/140`}>
                  <input id="note" className="field" maxLength={140} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
                </Field>
                <Button type="submit" size="lg" loading={busy} className="w-full sm:w-auto">
                  Review transaction
                </Button>
              </form>
            </Panel>
          )}

          {step === "review" && review && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
              <Panel title="Review and sign" description="Check every detail. A signed transaction cannot be edited.">
                <DetailList
                  items={[
                    ["From", <Hash key="f" value={review.sender_address} head={14} tail={10} />],
                    ["To", <span key="t" className="flex flex-col"><Hash value={review.receiver_address} head={14} tail={10} /><span className="text-xs text-muted">@{review.receiver_username}</span></span>],
                    ["Amount", <span key="a" className="text-lg font-semibold tabular-nums">{formatAmount(review.amount, { decimals: 8 })} MYC</span>],
                    ["Network fee", "0 MYC (simulation)"],
                    ["Note", review.note || <span className="text-muted">None</span>],
                    ["Nonce", review.nonce],
                    ["Balance after sending", `${formatAmount(review.balance_after, { decimals: 8 })} MYC available`],
                    ["Ledger", review.chain],
                  ]}
                />
                <form onSubmit={signAndSend} className="mt-5 space-y-4 border-t border-line pt-5">
                  {error && <ErrorState message={error} />}
                  <Field label="Password" htmlFor="sign-password" hint="Unlocks your private key for this one signature.">
                    <input id="sign-password" type="password" className="field" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus />
                  </Field>
                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" icon={PenLine} loading={busy}>
                      Sign and send
                    </Button>
                    <Button type="button" variant="secondary" disabled={busy} onClick={() => setStep("edit")}>
                      Edit details
                    </Button>
                  </div>
                </form>
              </Panel>
            </motion.div>
          )}

          {step === "done" && result && (
            <motion.div initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}>
              <Panel>
                <div className="flex flex-col items-center py-6 text-center">
                  <CheckCircle2 className="h-10 w-10 text-teal" />
                  <h2 className="mt-3 text-xl">{result.duplicate ? "Already submitted" : "Transaction signed"}</h2>
                  <p className="mt-1 max-w-md text-sm text-muted">
                    {result.duplicate
                      ? "This transfer was already sent, so it was not submitted twice."
                      : "It is now pending. It will be confirmed when the next block is mined."}
                  </p>
                  {result.tx_hash && <Hash value={result.tx_hash} className="mt-4" head={16} tail={12} />}
                  <div className="mt-6 flex flex-wrap justify-center gap-2">
                    {result.tx_id && (
                      <LinkButton to={`/transactions/${result.tx_id}`} variant="secondary">View transaction</LinkButton>
                    )}
                    <LinkButton to="/mining" variant="secondary">Mine a block</LinkButton>
                    <Button onClick={reset}>Send another</Button>
                  </div>
                </div>
              </Panel>
            </motion.div>
          )}
        </div>

        <div className="space-y-4">
          <Panel title="What happens when you send">
            <ol className="space-y-3 text-sm">
              {[
                "The server checks the receiver exists and your available balance covers the amount.",
                "Your password decrypts your private key in memory for a single signature.",
                "The payload is signed with ECDSA (secp256k1) and its SHA-256 hash becomes the transaction hash.",
                "The signature is verified and the transaction joins the pending pool with status Pending.",
                "A miner includes it in a block; balances update atomically and the status becomes Confirmed.",
              ].map((text, i) => (
                <li key={i} className="flex gap-3">
                  <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs ${(step === "review" && i < 1) || step === "done" ? "bg-teal/20 text-teal" : "bg-line text-muted"}`}>{i + 1}</span>
                  <span className="text-snow/85">{text}</span>
                </li>
              ))}
            </ol>
          </Panel>
          <Notice icon={ShieldCheck}>
            Double spending is blocked: pending outgoing transfers are subtracted from your available balance, and every block re-checks
            balances before confirming.
          </Notice>
        </div>
      </div>
    </>
  );
}
