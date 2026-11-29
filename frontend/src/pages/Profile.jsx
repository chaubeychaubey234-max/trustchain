import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import api, { errorMessage, fieldErrors } from "../api/client";
import { Button, DetailList, ErrorState, Field, Hash, PageHeader, Panel, Skeleton } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import useApi from "../hooks/useApi";
import { formatAmount, formatDate } from "../lib/format";

export default function Profile() {
  const { user, setUser } = useAuth();
  const wallet = useApi("/wallet/");
  const [form, setForm] = useState({ display_name: "", bio: "", email: "", ethereum_address: "" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (user) {
      setForm({
        display_name: user.profile?.display_name || "",
        bio: user.profile?.bio || "",
        email: user.email,
        ethereum_address: user.profile?.ethereum_address || "",
      });
    }
  }, [user]);

  async function save(e) {
    e.preventDefault();
    setSaving(true);
    setErrors({});
    setError("");
    try {
      const { data } = await api.patch("/auth/me/", {
        email: form.email,
        profile: { display_name: form.display_name, bio: form.bio, ethereum_address: form.ethereum_address.trim() },
      });
      setUser(data);
      toast.success("Profile saved");
    } catch (err) {
      const f = fieldErrors(err);
      const nested = err.response?.data?.errors?.profile || {};
      Object.entries(nested).forEach(([k, v]) => (f[k] = Array.isArray(v) ? v[0] : v));
      setErrors(f);
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  const w = wallet.data;
  return (
    <>
      <PageHeader title="Profile" description="Your account details and linked addresses." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Account">
          <form onSubmit={save} className="space-y-4">
            {error && <ErrorState message={error} />}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Username" hint="Usernames cannot be changed.">
                <input className="field" value={user?.username || ""} disabled />
              </Field>
              <Field label="Display name" htmlFor="p-name" error={errors.display_name}>
                <input id="p-name" className="field" maxLength={60} value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
              </Field>
            </div>
            <Field label="Email" htmlFor="p-email" error={errors.email}>
              <input id="p-email" type="email" className="field" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </Field>
            <Field label="Bio" htmlFor="p-bio" error={errors.bio} hint={`${form.bio.length}/280`}>
              <textarea id="p-bio" rows={3} className="field resize-none" maxLength={280} value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} />
            </Field>
            <Field label="Linked Ethereum address (MetaMask)" htmlFor="p-eth" error={errors.ethereum_address} hint="Public address only. Connecting MetaMask on the Smart contracts page fills this in.">
              <input id="p-eth" className="field font-mono text-[13px]" placeholder="0x…" value={form.ethereum_address} onChange={(e) => setForm({ ...form, ethereum_address: e.target.value })} />
            </Field>
            <Button type="submit" loading={saving}>Save profile</Button>
          </form>
        </Panel>
        <div className="space-y-4">
          <Panel title="Wallet profile">
            {wallet.loading ? (
              <Skeleton className="h-32 w-full" />
            ) : wallet.error ? (
              <ErrorState message={wallet.error} onRetry={wallet.reload} />
            ) : (
              <DetailList
                items={[
                  ["MyCoin address", <Hash key="a" value={w.address} head={10} tail={8} to="/wallet" />],
                  ["Balance", `${formatAmount(w.confirmed_balance, { decimals: 8 })} MYC`],
                  ["Transactions", w.transaction_counts.total],
                  ["Blocks mined", w.blocks_mined],
                ]}
              />
            )}
          </Panel>
          <Panel title="Membership">
            <DetailList
              items={[
                ["Member since", formatDate(user?.date_joined)],
                ["Role", user?.is_staff ? "Administrator (can mint tokens and deploy contracts)" : "Standard user"],
                ["Security", <Link key="s" to="/settings" className="link">Change password</Link>],
              ]}
            />
          </Panel>
        </div>
      </div>
    </>
  );
}
