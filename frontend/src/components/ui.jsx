import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, Check, Copy, Inbox, Loader2, RefreshCw, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import { useAuth } from "../context/AuthContext";
import { shortHash } from "../lib/format";

const BUTTON_VARIANTS = {
  primary: "bg-violet text-white hover:bg-violet-soft disabled:bg-violet/40",
  teal: "bg-teal text-ink hover:bg-teal-soft disabled:bg-teal/40",
  secondary: "border border-line bg-deep text-snow hover:border-muted/50 hover:bg-panel",
  ghost: "text-muted hover:bg-panel hover:text-snow",
  danger: "bg-rose/90 text-white hover:bg-rose",
};

export function Button({ variant = "primary", size = "md", loading = false, icon: Icon, children, className = "", ...props }) {
  const sizes = { sm: "h-8 px-3 text-sm gap-1.5", md: "h-10 px-4 text-sm gap-2", lg: "h-12 px-5 text-[15px] gap-2" };
  return (
    <button
      className={`inline-flex shrink-0 items-center justify-center rounded-lg font-medium transition-colors disabled:cursor-not-allowed ${sizes[size]} ${BUTTON_VARIANTS[variant]} ${className}`}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4" /> : null}
      {children}
    </button>
  );
}

/** A link styled as a button (never nest <button> inside <a>). */
export function LinkButton({ to, variant = "primary", size = "md", icon: Icon, children, className = "", ...props }) {
  const sizes = { sm: "h-8 px-3 text-sm gap-1.5", md: "h-10 px-4 text-sm gap-2", lg: "h-12 px-5 text-[15px] gap-2" };
  return (
    <Link
      to={to}
      className={`inline-flex shrink-0 items-center justify-center rounded-lg font-medium transition-colors ${sizes[size]} ${BUTTON_VARIANTS[variant]} ${className}`}
      {...props}
    >
      {Icon ? <Icon className="h-4 w-4" /> : null}
      {children}
    </Link>
  );
}

export function Panel({ title, description, action, children, className = "", padded = true }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            {title && <h2 className="text-[15px]">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={padded ? "p-5" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, icon: Icon, tone = "default", loading }) {
  const tones = { default: "text-snow", violet: "text-violet-soft", teal: "text-teal", amber: "text-amber", rose: "text-rose" };
  return (
    <div className="rounded-xl border border-line bg-deep/60 p-4">
      <div className="flex items-center gap-2 text-sm text-muted">
        {Icon && <Icon className="h-4 w-4" />}
        {label}
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-24" />
      ) : (
        <div className={`mt-1.5 text-2xl font-semibold tabular-nums ${tones[tone]}`}>{value}</div>
      )}
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

const STATUS_STYLES = {
  confirmed: "bg-teal/10 text-teal ring-teal/30",
  valid: "bg-teal/10 text-teal ring-teal/30",
  completed: "bg-teal/10 text-teal ring-teal/30",
  pending: "bg-amber/10 text-amber ring-amber/30",
  mining: "bg-violet/15 text-violet-soft ring-violet/30",
  failed: "bg-rose/10 text-rose ring-rose/30",
  invalid: "bg-rose/10 text-rose ring-rose/30",
  neutral: "bg-line/60 text-muted ring-line",
};

export function StatusBadge({ status, children }) {
  const key = (status || "neutral").toLowerCase();
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLES[key] || STATUS_STYLES.neutral}`}>
      <span className={`h-1.5 w-1.5 rounded-full bg-current ${key === "pending" || key === "mining" ? "animate-pulse" : ""}`} />
      {children || key.charAt(0).toUpperCase() + key.slice(1)}
    </span>
  );
}

export function CopyButton({ value, label = "Copy", className = "" }) {
  const [copied, setCopied] = useState(false);
  async function copy(event) {
    event.preventDefault();
    event.stopPropagation();
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      toast.success("Copied to clipboard");
      setTimeout(() => setCopied(false), 1500);
    } catch {
      toast.error("Clipboard is not available in this browser");
    }
  }
  return (
    <button type="button" onClick={copy} aria-label={label} title={label} className={`rounded-md p-1 text-muted transition-colors hover:bg-line hover:text-snow ${className}`}>
      {copied ? <Check className="h-3.5 w-3.5 text-teal" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}

/** Machine data (hash, address, signature) in monospace with optional link and copy. */
export function Hash({ value, to, full = false, head = 10, tail = 8, copy = true, className = "" }) {
  const auth = useAuth();
  if (!value) return <span className="text-muted">—</span>;
  const expand = full || auth?.user?.profile?.compact_hashes === false;
  const text = expand ? value : shortHash(value, head, tail);
  const body = <span className={`font-mono text-[13px] ${expand ? "break-all" : ""}`}>{text}</span>;
  return (
    <span className={`inline-flex max-w-full items-center gap-1 ${className}`} title={value}>
      {to ? (
        <Link to={to} className="text-violet-soft hover:underline">
          {body}
        </Link>
      ) : (
        body
      )}
      {copy && <CopyButton value={value} />}
    </span>
  );
}

export function Skeleton({ className = "" }) {
  return <div className={`animate-pulse rounded-md bg-line/70 ${className}`} />;
}

export function SkeletonRows({ rows = 5 }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, children, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 rounded-xl border border-line bg-deep p-3 text-muted">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="text-[15px]">{title}</h3>
      {children && <p className="mt-1 max-w-sm text-sm text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-rose/30 bg-rose/5 p-4 text-sm">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose" />
      <div className="flex-1">
        <p className="text-snow">{message}</p>
      </div>
      {onRetry && (
        <Button variant="ghost" size="sm" icon={RefreshCw} onClick={() => onRetry()}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function Notice({ tone = "info", icon: Icon, children, className = "" }) {
  const tones = {
    info: "border-violet/30 bg-violet/5",
    success: "border-teal/30 bg-teal/5",
    warning: "border-amber/30 bg-amber/5",
    danger: "border-rose/30 bg-rose/5",
  };
  return (
    <div className={`flex items-start gap-3 rounded-xl border p-4 text-sm ${tones[tone]} ${className}`}>
      {Icon && <Icon className="mt-0.5 h-4 w-4 shrink-0 text-muted" />}
      <div className="flex-1 text-snow/90">{children}</div>
    </div>
  );
}

export function Field({ label, hint, error, children, htmlFor }) {
  return (
    <div>
      {label && (
        <label htmlFor={htmlFor} className="mb-1.5 block text-sm font-medium text-snow/90">
          {label}
        </label>
      )}
      {children}
      {error ? <p className="mt-1.5 text-xs text-rose">{error}</p> : hint ? <p className="mt-1.5 text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, width = "max-w-lg" }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose?.();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
          <div className="absolute inset-0 bg-ink/80 backdrop-blur-sm" onClick={onClose} />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={title}
            className={`relative w-full ${width} rounded-2xl border border-line bg-panel shadow-2xl shadow-black/40`}
            initial={{ y: 12, scale: 0.98 }}
            animate={{ y: 0, scale: 1 }}
            exit={{ y: 12, scale: 0.98 }}
            transition={{ type: "spring", stiffness: 380, damping: 32 }}
          >
            <div className="flex items-center justify-between border-b border-line px-5 py-4">
              <h2 className="text-base">{title}</h2>
              <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-line hover:text-snow" aria-label="Close">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-5">{children}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function ConfirmDialog({ open, onClose, onConfirm, title, children, confirmLabel = "Confirm", loading, variant = "primary" }) {
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <div className="text-sm text-muted">{children}</div>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} disabled={loading}>
          Cancel
        </Button>
        <Button variant={variant} onClick={onConfirm} loading={loading}>
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  );
}

export function Pagination({ page, pages, onChange }) {
  if (!pages || pages <= 1) return null;
  return (
    <div className="flex items-center justify-between border-t border-line px-5 py-3 text-sm text-muted">
      <span>
        Page {page} of {pages}
      </span>
      <div className="flex gap-2">
        <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          Previous
        </Button>
        <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next
        </Button>
      </div>
    </div>
  );
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="inline-flex rounded-lg border border-line bg-deep p-1" role="tablist">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          role="tab"
          aria-selected={value === tab.value}
          onClick={() => onChange(tab.value)}
          className={`rounded-md px-3 py-1.5 text-sm transition-colors ${value === tab.value ? "bg-panel text-snow shadow-sm" : "text-muted hover:text-snow"}`}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ checked, onChange, label, description, disabled }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4">
      <span>
        <span className="block text-sm font-medium">{label}</span>
        {description && <span className="mt-0.5 block text-sm text-muted">{description}</span>}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors ${checked ? "bg-violet" : "bg-line"}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-transform ${checked ? "translate-x-5" : "translate-x-0.5"}`} />
      </button>
    </label>
  );
}

/** Two-column definition list used on detail pages. */
export function DetailList({ items }) {
  return (
    <dl className="divide-y divide-line">
      {items.filter(Boolean).map(([term, value]) => (
        <div key={term} className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-[180px_1fr] sm:gap-4">
          <dt className="text-sm text-muted">{term}</dt>
          <dd className="min-w-0 text-sm">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
