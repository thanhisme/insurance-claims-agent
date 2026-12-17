import { STATUS_FILLS, STATUS_HELP, STATUS_ORDER, StatusIcon } from "@/components/statusStyles";
import { STATUS_LABELS } from "@/lib/format";
import type { ClaimStatus } from "@/lib/types";

/**
 * One coloured card per state with its number of claims; each card opens that state, its "i" says what the state means.
 * @param counts - the number of claims in every state.
 * @param selected - the state now shown below, none when the cards only link elsewhere.
 * @param onSelect - show the claims of a state.
 */
export function StatusCards({
  counts,
  selected,
  onSelect,
}: {
  counts: Record<ClaimStatus, number>;
  selected?: ClaimStatus;
  onSelect: (status: ClaimStatus) => void;
}) {
  return (
    <ul className="grid shrink-0 grid-cols-2 gap-2 @xl:grid-cols-4 @3xl:grid-cols-7">
      {STATUS_ORDER.map((status) => (
        <li
          key={status}
          className={`relative flex rounded-xl ${STATUS_FILLS[status]} ${
            selected === status ? "ring-4 ring-zinc-900/60 dark:ring-white/80" : "hover:brightness-110"
          }`}
        >
          <button
            className="flex w-full cursor-pointer flex-col justify-between gap-1 rounded-xl px-3 py-2 text-left"
            aria-pressed={selected === undefined ? undefined : selected === status}
            onClick={() => onSelect(status)}
          >
            <span className="pr-4 text-xs font-semibold leading-tight">{STATUS_LABELS[status]}</span>
            <span className="flex items-center justify-between">
              <span className="text-2xl font-semibold tabular-nums">{counts[status]}</span>
              <StatusIcon status={status} />
            </span>
          </button>
          {/* A sibling of the card button, because a button cannot hold another one. */}
          <button
            className="absolute right-1.5 top-1.5 flex size-4 cursor-pointer items-center justify-center rounded-full border border-current text-[10px] font-semibold leading-none opacity-70 hover:opacity-100"
            aria-label={`What "${STATUS_LABELS[status]}" means`}
            popoverTarget={`status-help-${status}`}
          >
            i
          </button>
          {/* The browser closes it on Escape or a click elsewhere. */}
          <div
            id={`status-help-${status}`}
            popover="auto"
            className="m-auto max-w-xs rounded-xl border border-zinc-300 bg-white p-4 text-zinc-900 shadow-xl backdrop:bg-black/40 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
          >
            <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold">
              <span className={`rounded-full px-2.5 py-0.5 text-xs ${STATUS_FILLS[status]}`}>{STATUS_LABELS[status]}</span>
            </h3>
            <p className="text-sm">{STATUS_HELP[status]}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
