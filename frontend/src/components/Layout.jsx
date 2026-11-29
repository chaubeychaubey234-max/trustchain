import {
  ArrowDownToLine,
  Blocks,
  FileCode2,
  History,
  LayoutDashboard,
  ListOrdered,
  LogOut,
  Menu,
  Pickaxe,
  Search,
  Send,
  Settings,
  ShieldCheck,
  User,
  Wallet,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import Logo from "./Logo";
import { ErrorState, Skeleton } from "./ui";

// The navigation is grouped by ledger so the two systems are never confused.
const NAV = [
  {
    group: "Simulation ledger",
    note: "Python blockchain with MyCoin",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { to: "/wallet", label: "My wallet", icon: Wallet },
      { to: "/send", label: "Send", icon: Send },
      { to: "/receive", label: "Receive", icon: ArrowDownToLine },
      { to: "/transactions", label: "Transactions", icon: ListOrdered },
      { to: "/mining", label: "Mining", icon: Pickaxe },
      { to: "/explorer", label: "Explorer", icon: Blocks },
      { to: "/validation", label: "Validation", icon: ShieldCheck },
    ],
  },
  {
    group: "Ethereum (Ganache)",
    note: "Solidity contracts and MetaMask",
    items: [
      { to: "/contracts", label: "Smart contracts", icon: FileCode2 },
      { to: "/contracts/history", label: "Contract history", icon: History },
    ],
  },
  {
    group: "Account",
    items: [
      { to: "/profile", label: "Profile", icon: User },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

function Sidebar({ onNavigate }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <div className="flex h-full flex-col">
      <Link to="/dashboard" className="flex items-center gap-2.5 px-5 py-5" onClick={onNavigate}>
        <Logo />
      </Link>
      <nav className="scroll-thin flex-1 space-y-6 overflow-y-auto px-3 pb-6">
        {NAV.map((section) => (
          <div key={section.group}>
            <div className="px-2 pb-2">
              <div className="text-xs font-medium text-snow/70">{section.group}</div>
              {section.note && <div className="text-2xs text-muted/70">{section.note}</div>}
            </div>
            <ul className="space-y-0.5">
              {section.items.map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={to === "/contracts"}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                        isActive ? "bg-violet/15 text-snow" : "text-muted hover:bg-panel hover:text-snow"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon className={`h-4 w-4 ${isActive ? "text-violet-soft" : ""}`} />
                        {label}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="border-t border-line p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-violet/20 text-sm font-semibold text-violet-soft">
            {(user?.profile?.display_name || user?.username || "?").charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm">{user?.profile?.display_name || user?.username}</div>
            <div className="truncate text-xs text-muted">@{user?.username}</div>
          </div>
          <button
            onClick={async () => {
              await logout();
              navigate("/login");
            }}
            className="rounded-md p-1.5 text-muted hover:bg-panel hover:text-snow"
            aria-label="Log out"
            title="Log out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function TopSearch() {
  const [q, setQ] = useState("");
  const navigate = useNavigate();
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (q.trim()) navigate(`/explorer?q=${encodeURIComponent(q.trim())}`);
        setQ("");
      }}
      className="relative w-full max-w-md"
    >
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search block number, hash, transaction or address"
        className="field h-9 py-0 pl-9"
        aria-label="Search the ledger"
      />
    </form>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 hidden w-64 border-r border-line bg-deep lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink/80" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-line bg-deep">
            <button className="absolute right-3 top-5 rounded-md p-1 text-muted" onClick={() => setOpen(false)} aria-label="Close menu">
              <X className="h-5 w-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-ink/90 px-4 backdrop-blur sm:px-6">
          <button className="rounded-md p-1.5 text-muted lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          <TopSearch />
          <span className="ml-auto hidden rounded-full border border-amber/30 px-2.5 py-0.5 text-xs text-amber sm:inline">
            Educational simulation, no real money
          </span>
        </header>
        <main className="ledger-grid flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

export function ProtectedRoute({ children }) {
  const { user, loading, connectionError, restoreSession } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="w-64 space-y-3">
          <Skeleton className="h-6 w-32" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-2/3" />
        </div>
      </div>
    );
  }
  if (!user && connectionError) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div className="w-full max-w-md">
          <ErrorState message={connectionError} onRetry={restoreSession} />
        </div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

export function GuestRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user) return <Navigate to="/dashboard" replace />;
  return children;
}
