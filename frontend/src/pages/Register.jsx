import { KeyRound } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import toast from "react-hot-toast";
import { errorMessage, fieldErrors } from "../api/client";
import { Button, ErrorState, Field, Notice } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { AuthShell } from "./Login";

function strength(password) {
  let score = 0;
  if (password.length >= 8) score++;
  if (password.length >= 12) score++;
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score++;
  if (/\d/.test(password)) score++;
  if (/[^A-Za-z0-9]/.test(password)) score++;
  return Math.min(score, 4);
}

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", email: "", display_name: "", password: "", confirm_password: "" });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const score = strength(form.password);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setErrors({});
    setError("");
    if (form.password !== form.confirm_password) {
      setErrors({ confirm_password: "Passwords do not match." });
      return;
    }
    setLoading(true);
    try {
      await register(form);
      toast.success("Account created. Your MyCoin wallet is ready.");
      navigate("/wallet", { replace: true });
    } catch (err) {
      const fields = fieldErrors(err);
      setErrors(fields);
      if (!Object.keys(fields).length) setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthShell
      title="Create your account"
      subtitle="A MyCoin wallet with its own key pair is created for you."
      footer={
        <>
          Already registered?{" "}
          <Link to="/login" className="link">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <ErrorState message={error} />}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Username" htmlFor="username" error={errors.username}>
            <input id="username" className={`field ${errors.username ? "field-error" : ""}`} autoComplete="username" required value={form.username} onChange={set("username")} />
          </Field>
          <Field label="Display name" htmlFor="display_name" error={errors.display_name}>
            <input id="display_name" className="field" value={form.display_name} onChange={set("display_name")} placeholder="Optional" />
          </Field>
        </div>
        <Field label="Email" htmlFor="email" error={errors.email}>
          <input id="email" type="email" className={`field ${errors.email ? "field-error" : ""}`} autoComplete="email" required value={form.email} onChange={set("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password} hint="At least 8 characters. Avoid common or all-number passwords.">
          <input id="password" type="password" className={`field ${errors.password ? "field-error" : ""}`} autoComplete="new-password" required value={form.password} onChange={set("password")} />
          <div className="mt-2 flex gap-1" aria-hidden="true">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className={`h-1 flex-1 rounded-full ${i < score ? (score >= 3 ? "bg-teal" : "bg-amber") : "bg-line"}`} />
            ))}
          </div>
        </Field>
        <Field label="Confirm password" htmlFor="confirm_password" error={errors.confirm_password}>
          <input id="confirm_password" type="password" className={`field ${errors.confirm_password ? "field-error" : ""}`} autoComplete="new-password" required value={form.confirm_password} onChange={set("confirm_password")} />
        </Field>
        <Notice icon={KeyRound} tone="warning">
          Your password also encrypts your wallet's private key. TrustChain cannot recover it if you forget the password.
        </Notice>
        <Button type="submit" className="w-full" size="lg" loading={loading}>
          Create account
        </Button>
      </form>
    </AuthShell>
  );
}
