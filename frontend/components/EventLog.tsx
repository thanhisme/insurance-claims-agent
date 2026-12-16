import type { AuditEvent } from "@/lib/types";

/** The audit trail of one claim, oldest first. */
export function EventLog({ claimId, events }: { claimId: string; events: AuditEvent[] }) {
  return (
    <section>
      <h2>History of {claimId}</h2>
      {events.length === 0 ? (
        <p className="muted">Nothing has happened yet.</p>
      ) : (
        <ul className="list">
          {events.map((event, index) => (
            <li key={index}>
              <code>{event.event_type}</code> by {event.actor} <span className="muted">{event.occurred_at}</span>
              <div className="description">{event.detail}</div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
