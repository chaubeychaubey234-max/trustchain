import { Link } from "react-router-dom";
import Logo from "../components/Logo";

export default function NotFound() {
  return (
    <div className="ledger-grid flex min-h-screen flex-col items-center justify-center px-4 text-center">
      <Logo size="lg" />
      <h1 className="mt-8 text-3xl">This page is not on the chain</h1>
      <p className="mt-2 text-muted">The address you followed does not match any page.</p>
      <div className="mt-6 flex gap-3">
        <Link to="/dashboard" className="rounded-lg bg-violet px-4 py-2 text-sm font-medium text-white hover:bg-violet-soft">Go to dashboard</Link>
        <Link to="/" className="rounded-lg border border-line px-4 py-2 text-sm hover:bg-panel">Home</Link>
      </div>
    </div>
  );
}
