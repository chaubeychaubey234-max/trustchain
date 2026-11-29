import { ArrowDownLeft, ArrowUpRight, Pickaxe } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { formatAmount, shortHash, timeAgo } from "../lib/format";
import { StatusBadge } from "./ui";

const DIRECTION = {
  sent: { icon: ArrowUpRight, label: "Sent", tone: "text-rose", sign: "−" },
  received: { icon: ArrowDownLeft, label: "Received", tone: "text-teal", sign: "+" },
  mined: { icon: Pickaxe, label: "Block reward", tone: "text-violet-soft", sign: "+" },
};

export default function TransactionTable({ transactions, showDirection = true, compact = false }) {
  const navigate = useNavigate();
  return (
    <div className="scroll-thin overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-line text-left text-xs text-muted">
            <th className="px-5 py-2.5 font-medium">{showDirection ? "Type" : "Kind"}</th>
            <th className="px-3 py-2.5 font-medium">Counterparty</th>
            <th className="px-3 py-2.5 font-medium">Hash</th>
            {!compact && <th className="px-3 py-2.5 font-medium">Block</th>}
            <th className="px-3 py-2.5 font-medium">Status</th>
            <th className="px-3 py-2.5 text-right font-medium">Amount (MYC)</th>
            <th className="px-5 py-2.5 text-right font-medium">Time</th>
          </tr>
        </thead>
        <tbody>
          {transactions.map((tx) => {
            const dir = DIRECTION[tx.direction] || (tx.kind === "reward" ? DIRECTION.mined : null);
            const Icon = dir?.icon || ArrowUpRight;
            const counterparty =
              tx.direction === "sent" ? tx.receiver_username || tx.receiver_address : tx.kind === "reward" ? "Coinbase" : tx.sender_username || tx.sender_address;
            return (
              <tr
                key={tx.tx_id}
                onClick={() => navigate(`/transactions/${tx.tx_id}`)}
                className="cursor-pointer border-b border-line/60 transition-colors last:border-0 hover:bg-deep/70"
              >
                <td className="px-5 py-3">
                  <span className="flex items-center gap-2">
                    <span className={`rounded-md bg-deep p-1 ${dir?.tone || "text-muted"}`}>
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    {showDirection && dir ? dir.label : tx.kind === "reward" ? "Reward" : "Transfer"}
                  </span>
                </td>
                <td className="max-w-[160px] truncate px-3 py-3 text-snow/90">{counterparty}</td>
                <td className="px-3 py-3 font-mono text-[13px]">
                  <Link to={`/transactions/${tx.tx_id}`} onClick={(e) => e.stopPropagation()} className="text-muted hover:text-violet-soft hover:underline">
                    {shortHash(tx.tx_hash, 8, 4)}
                  </Link>
                </td>
                {!compact && <td className="px-3 py-3 text-muted">{tx.block_index ?? "—"}</td>}
                <td className="px-3 py-3">
                  <StatusBadge status={tx.status} />
                </td>
                <td className={`px-3 py-3 text-right font-medium tabular-nums ${showDirection && dir ? dir.tone : ""}`}>
                  {showDirection && dir ? dir.sign : ""}
                  {formatAmount(tx.amount, { decimals: 8 })}
                </td>
                <td className="whitespace-nowrap px-5 py-3 text-right text-muted">{timeAgo(tx.timestamp)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
