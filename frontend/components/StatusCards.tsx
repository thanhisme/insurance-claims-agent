import { STATUS_FILLS, STATUS_ORDER, StatusIcon } from "@/components/statusStyles";
import { STATUS_LABELS } from "@/lib/format";
import type { ClaimStatus } from "@/lib/types";

/**
 * One coloured card per state with its number of claims; each card opens that state.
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
        <li key={status} className="flex">
          <button
            className={`flex w-full cursor-pointer flex-col justify-between gap-1 rounded-xl px-3 py-2 text-left ${STATUS_FILLS[status]} ${
              selected === status ? "ring-4 ring-zinc-900/60 dark:ring-white/80" : "hover:brightness-110"
            }`}
            aria-pressed={selected === undefined ? undefined : selected === status}
            onClick={() => onSelect(status)}
          >
            <span className="text-xs font-semibold leading-tight">{STATUS_LABELS[status]}</span>
            <span className="flex items-center justify-between">
              <span className="text-2xl font-semibold tabular-nums">{counts[status]}</span>
              <StatusIcon status={status} />
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
