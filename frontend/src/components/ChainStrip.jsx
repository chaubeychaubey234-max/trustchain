import { motion } from "framer-motion";
import { Link } from "react-router-dom";

/**
 * The connected-chain visual. Each block shows the head of its own hash and
 * the head of the previous_hash it points to; the connector between two
 * blocks turns red when block[n].previous_hash !== block[n-1].hash.
 */
export default function ChainStrip({ blocks = [], linkTo = true, highlight, animate = false }) {
  if (!blocks.length) return null;
  return (
    <div className="scroll-thin -mx-1 overflow-x-auto pb-2">
      <ol className="flex min-w-max items-stretch px-1">
        {blocks.map((block, i) => {
          const prev = blocks[i - 1];
          const linked = !prev || block.previous_hash === prev.hash;
          const invalid = block.valid === false;
          const isHighlight = highlight === block.index || block.tampered;
          const card = (
            <div
              className={`w-44 rounded-xl border bg-deep p-3 transition-colors ${
                invalid ? "border-rose/60" : isHighlight ? "border-violet" : "border-line hover:border-muted/50"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">#{block.index}</span>
                {block.tx_count !== undefined && <span className="text-xs text-muted">{block.tx_count} tx</span>}
                {block.tampered && <span className="text-xs text-violet-soft">edited</span>}
              </div>
              <div className="mt-2 space-y-1.5">
                <div>
                  <div className="text-2xs text-muted">Hash</div>
                  <div className={`font-mono text-xs ${invalid ? "text-rose" : "text-teal"}`}>{block.hash.slice(0, 14)}…</div>
                </div>
                <div>
                  <div className="text-2xs text-muted">Previous</div>
                  <div className={`font-mono text-xs ${linked ? "text-snow/70" : "text-rose"}`}>{block.previous_hash.slice(0, 14)}…</div>
                </div>
              </div>
            </div>
          );
          return (
            <motion.li
              key={`${block.index}-${block.hash}`}
              className="flex items-center"
              initial={animate ? { opacity: 0, x: -8 } : false}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: animate ? i * 0.06 : 0 }}
            >
              {i > 0 && (
                <div className="flex w-8 items-center" aria-label={linked ? "hash link valid" : "hash link broken"}>
                  <div className={`h-0 flex-1 border-t-2 ${linked ? "border-teal/60" : "border-dashed border-rose"}`} />
                </div>
              )}
              {linkTo ? (
                <Link to={`/explorer/blocks/${block.index}`} className="block rounded-xl">
                  {card}
                </Link>
              ) : (
                card
              )}
            </motion.li>
          );
        })}
      </ol>
    </div>
  );
}
