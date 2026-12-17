/**
 * The assistant's mark: a speech bubble holding a spark.
 * @param className - size and colour; the mark is drawn in the current text colour.
 */
export function AssistantIcon({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3c-5 0-9 3.5-9 8 0 2.1.9 4 2.4 5.4L4.5 21l4.7-2.4c.9.2 1.8.4 2.8.4 5 0 9-3.5 9-8s-4-8-9-8Z" />
      <path d="M12 7.5l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1Z" fill="currentColor" stroke="none" />
    </svg>
  );
}
