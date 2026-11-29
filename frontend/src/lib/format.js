export function formatAmount(value, { decimals = 4, trim = true } = {}) {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (!Number.isFinite(num)) return String(value);
  const text = num.toLocaleString("en-US", { minimumFractionDigits: trim ? 0 : decimals, maximumFractionDigits: decimals });
  return text;
}

export function shortHash(value, head = 8, tail = 6) {
  if (!value) return "—";
  const s = String(value);
  return s.length <= head + tail + 1 ? s : `${s.slice(0, head)}…${s.slice(-tail)}`;
}

export function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "medium" });
}

export function timeAgo(value) {
  if (!value) return "—";
  const seconds = Math.round((Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 5) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

export function formatNumber(value) {
  if (value === null || value === undefined) return "—";
  return Number(value).toLocaleString("en-US");
}

/** Convert an 18-decimal integer string (ERC-20 base units) to a readable amount. */
export function fromBaseUnits(raw, decimals = 18) {
  if (!raw && raw !== 0) return "—";
  try {
    const big = BigInt(raw);
    const base = 10n ** BigInt(decimals);
    const whole = big / base;
    const frac = (big % base).toString().padStart(decimals, "0").replace(/0+$/, "").slice(0, 6);
    return `${whole.toLocaleString("en-US")}${frac ? "." + frac : ""}`;
  } catch {
    return String(raw);
  }
}
