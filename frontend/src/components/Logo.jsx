export default function Logo({ size = "md" }) {
  const box = size === "lg" ? "h-9 w-9" : "h-7 w-7";
  return (
    <span className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className={box} aria-hidden="true">
        <rect x="3" y="9" width="11" height="14" rx="2.5" fill="none" stroke="#6C63FF" strokeWidth="2.4" />
        <rect x="18" y="9" width="11" height="14" rx="2.5" fill="none" stroke="#00D4AA" strokeWidth="2.4" />
        <path d="M14 16h4" stroke="#F5F7FA" strokeWidth="2.4" strokeLinecap="round" />
      </svg>
      <span className={`font-semibold tracking-tight ${size === "lg" ? "text-xl" : "text-[17px]"}`}>TrustChain</span>
    </span>
  );
}
