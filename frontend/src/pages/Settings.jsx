import { KeyRound, LogOut } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage, fieldErrors, tokens } from "../api/client";
import { Button, ConfirmDialog, DetailList, ErrorState, Field, Notice, PageHeader, Panel, SkeletonRows, Toggle } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import useApi from "../hooks/useApi";
import { formatAmount, formatNumber } from "../lib/format";

function ChangePassword() {
  const [form, setForm] = useState({ old_password: "", new_password: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setErrors({});
    if (form.new_password !== form.confirm) return setErrors({ confirm: "Passwords do not match." });
    setSaving(true);
    try {
      const { data } = await api.post("/auth/change-password/", { old_password: form.old_password, new_password: form.new_password });
      tokens.set({ access: data.access, refresh: data.refresh });
      setForm({ old_password: "", new_password: "", confirm: "" });
      toast.success("Password changed. Your wallet key was re-encrypted and other sessions were logged out.");
    } catch (err) {
      const f = fieldErrors(err);
      setErrors(Object.keys(f).length ? f : { form: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Panel title="Change password" description="Your wallet's private key is re-encrypted with the new password, and every other logged-in session ends. The key pair and address stay the same.">
      <form onSubmit={submit} className="max-w-md space-y-4">
        {errors.form && <ErrorState message={errors.form} />}
        <Field label="Current password" htmlFor="s-old" error={errors.old_password}>
          <input id="s-old" type="password" className="field" autoComplete="current-password" value={form.old_password} onChange={(e) => setForm({ ...form, old_password: e.target.value })} required />
        </Field>
        <Field label="New password" htmlFor="s-new" error={errors.new_password}>
          <input id="s-new" type="password" className="field" autoComplete="new-password" value={form.new_password} onChange={(e) => setForm({ ...form, new_password: e.target.value })} required />
        </Field>
        <Field label="Confirm new password" htmlFor="s-confirm" error={errors.confirm}>
          <input id="s-confirm" type="password" className="field" autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} required />
        </Field>
        <Button type="submit" icon={KeyRound} loading={saving}>Change password</Button>
      </form>
    </Panel>
  );
}

function Preferences() {
  const { user, setUser } = useAuth();
  const [saving, setSaving] = useState(false);
  async function update(key, value) {
    setSaving(true);
    try {
      const { data } = await api.patch("/auth/me/", { profile: { [key]: value } });
      setUser(data);
      toast.success("Preference saved");
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }
  return (
    <Panel title="Preferences">
      <div className="space-y-5">
        <Toggle
          checked={user?.profile?.auto_refresh ?? true}
          disabled={saving}
          onChange={(v) => update("auto_refresh", v)}
          label="Auto-refresh the dashboard"
          description="Reload balances and blocks every 10 seconds while the dashboard is open."
        />
        <Toggle
          checked={user?.profile?.compact_hashes ?? true}
          disabled={saving}
          onChange={(v) => update("compact_hashes", v)}
          label="Shorten long hashes"
          description="Show hashes as the first and last characters. Hover or copy to see the full value."
        />
      </div>
    </Panel>
  );
}

export default function SettingsPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const config = useApi("/system/config/");
  const [confirm, setConfirm] = useState(false);
  const c = config.data;

  return (
    <>
      <PageHeader title="Settings" description="Security, preferences and the parameters this TrustChain node runs with." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChangePassword />
        <div className="space-y-4">
          <Preferences />
          <Panel title="Session">
            <p className="text-sm text-muted">Logging out revokes your refresh token on the server.</p>
            <Button className="mt-4" variant="danger" icon={LogOut} onClick={() => setConfirm(true)}>Log out</Button>
          </Panel>
        </div>
      </div>
      <Panel className="mt-4" title="Network parameters" description="Read-only. Change them in backend/.env and restart Django.">
        {config.loading ? (
          <SkeletonRows rows={5} />
        ) : config.error ? (
          <ErrorState message={config.error} onRetry={config.reload} />
        ) : (
          <div className="grid grid-cols-1 gap-x-8 lg:grid-cols-2">
            <DetailList
              items={[
                ["Simulation chain ID", <span key="c" className="font-mono text-[13px]">{c.simulation_chain_id}</span>],
                ["Consensus", c.consensus],
                ["Mining difficulty", `${c.mining_difficulty} leading zero bits (about ${formatNumber(2 ** c.mining_difficulty)} hashes per block)`],
                ["Block reward", `${formatAmount(c.block_reward)} MYC`],
                ["Max transactions per block", c.max_transactions_per_block],
              ]}
            />
            <DetailList
              items={[
                ["Signatures", c.signature_algorithm],
                ["Hashing", c.hash_algorithm],
                ["Ethereum RPC", <span key="r" className="font-mono text-[13px]">{c.eth_rpc_url}</span>],
                ["Expected Ethereum chain ID", c.eth_expected_chain_id],
                ["Token faucet amount", `${c.token_faucet_amount} MYC (ERC-20)`],
              ]}
            />
          </div>
        )}
        <Notice tone="warning" className="mt-4">
          TrustChain is an educational simulation. MyCoin has no monetary value; never use real funds or real private keys with it.
        </Notice>
      </Panel>
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title="Log out of TrustChain?"
        confirmLabel="Log out"
        variant="danger"
        onConfirm={async () => {
          await logout();
          navigate("/login");
        }}
      >
        You will need your password to log in and to sign transactions again.
      </ConfirmDialog>
    </>
  );
}
