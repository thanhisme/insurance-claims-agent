import { STATUS_FILLS, STATUS_HELP, STATUS_ORDER, StatusIcon } from "@/components/statusStyles";
import { STATUS_LABELS } from "@/lib/format";
import type { ClaimStatus } from "@/lib/types";

const TIP_WIDTH = 224; // pixels, the same as the w-56 class of the tooltip
const TIP_GAP = 8; // space kept to the button above and to the window edges

/** Put a tooltip just under its button, moved inwards when it would leave the window. */
function placeUnder(button: HTMLElement, tip: HTMLElement) {
  const anchor = button.getBoundingClientRect();
  const left = Math.min(Math.max(anchor.right - TIP_WIDTH, TIP_GAP), window.innerWidth - TIP_WIDTH - TIP_GAP);
  tip.style.left = `${left}px`;
  tip.style.top = `${anchor.bottom + TIP_GAP}px`;
}

/**
 * One coloured card per state with its number of claims; each card opens that state, its "i" shows a tooltip on click.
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
            onClick={(event) => placeUnder(event.currentTarget, event.currentTarget.nextElementSibling as HTMLElement)}
          >
            i
          </button>
          {/* A popover, so the browser closes it on Escape or a click elsewhere; it has no backdrop. */}
          <p
            id={`status-help-${status}`}
            popover="auto"
            role="tooltip"
            className="fixed inset-auto m-0 w-56 rounded-md border border-zinc-300 bg-white px-3 py-2 text-xs font-normal text-zinc-800 shadow-lg dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100"
          >
            {STATUS_HELP[status]}
          </p>
        </li>
      ))}
    </ul>
  );
}
