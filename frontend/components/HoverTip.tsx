/**
 * The bubble shown under a control while the pointer rests on it or the keyboard focus is on it.
 * The parent must have the classes "group relative".
 * @param id - lets the control point at this text with aria-describedby.
 * @param children - the explanation, one or two short sentences.
 */
export function HoverTip({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <p
      id={id}
      role="tooltip"
      className="pointer-events-none absolute left-1/2 top-full z-20 mt-2 hidden w-56 -translate-x-1/2 rounded-md border border-zinc-300 bg-white px-3 py-2 text-xs text-zinc-800 shadow-lg group-has-focus-visible:block group-hover:block dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100"
    >
      {children}
    </p>
  );
}
