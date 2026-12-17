import type { AuditEvent } from "@/lib/types";

/** The audit trail of one claim, oldest first. */
export function EventLog({ events }: { events: AuditEvent[] }) {
  return (
    <div>
      {events.length === 0 ? (
        <p className="text-sm text-zinc-500">Nothing has happened yet.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {events.map((event, index) => (
            <li key={index} className="item">
              <div className="flex flex-wrap items-center gap-2">
                <span className="badge">{event.event_type}</span>
                <span className="text-sm">{event.actor}</span>
                <span className="text-xs text-zinc-500">{event.occurred_at}</span>
              </div>
              <p className="mt-1 text-sm">{event.detail}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
