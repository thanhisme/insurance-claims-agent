import type { CitedClause, EvidenceRecord, PolicyClause, RetrievedClause } from "@/lib/types";

const KIND_LABELS: Record<string, string> = { claim_run: "Agent run", chat: "Message to the agent" };

/** One clause; its wording opens on demand. */
function Clause({ clause, note }: { clause: PolicyClause; note?: string }) {
  return (
    <details>
      <summary className="cursor-pointer text-sm">
        <span className="font-semibold">{clause.clause_id}</span> {clause.title}
        {note && <span className="text-xs text-zinc-500"> · {note}</span>}
      </summary>
      <p className="mt-1 rounded bg-zinc-50 px-3 py-2 text-sm dark:bg-zinc-950">{clause.text}</p>
    </details>
  );
}

/** The search hits of one run, under the words that were searched for. */
function Searches({ clauses }: { clauses: RetrievedClause[] }) {
  // Map.groupBy would do this, but it is missing in some browsers Next.js still supports.
  const byQuery = new Map<string, RetrievedClause[]>();
  for (const clause of clauses) byQuery.set(clause.query, [...(byQuery.get(clause.query) ?? []), clause]);
  return [...byQuery].map(([query, hits]) => (
    <div key={query} className="flex flex-col gap-1">
      <p className="mt-2 text-xs text-zinc-500">Searched: “{query}”</p>
      {hits.map((hit, index) => (
        <Clause key={index} clause={hit} note={`match ${hit.score.toFixed(2)}`} />
      ))}
    </div>
  ));
}

/** Where a cited clause came from, when the agent's searches below do not show it. */
function citedNote(clause: CitedClause, lookedUp: Set<string>) {
  if (clause.by_system) return "added by system rules";
  return lookedUp.has(clause.clause_id) ? undefined : "not from a search";
}

/** What one run cited and retrieved. */
function Run({ record }: { record: EvidenceRecord }) {
  const lookedUp = new Set(record.retrieved_clauses.map((clause) => clause.clause_id));
  return (
    <div className="flex flex-col gap-1">
      {record.cited_clauses.length > 0 && (
        <>
          <h3 className="mt-2 text-xs font-semibold text-zinc-500">Decision rests on</h3>
          <p className="text-xs text-zinc-500">The system adds the clauses of the rules it applied.</p>
          {record.cited_clauses.map((clause) => (
            <Clause key={clause.clause_id} clause={clause} note={citedNote(clause, lookedUp)} />
          ))}
        </>
      )}
      {record.retrieved_clauses.length > 0 && (
        <>
          <h3 className="mt-3 text-xs font-semibold text-zinc-500">Looked up by the agent</h3>
          <Searches clauses={record.retrieved_clauses} />
        </>
      )}
    </div>
  );
}

/** The policy clauses behind a claim, newest run first, so a decision can be traced to the wording it used. */
export function EvidencePanel({ records }: { records: EvidenceRecord[] }) {
  return (
    <div>
      {records.length === 0 ? (
        <p className="text-sm text-zinc-500">No clause has been looked up or cited yet.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {records.toReversed().map((record, index) => (
            <li key={records.length - index} className="item">
              <details open={index === 0}>
                <summary className="cursor-pointer text-xs text-zinc-500">
                  {KIND_LABELS[record.kind] ?? record.kind} by {record.actor} at {record.occurred_at}
                </summary>
                <Run record={record} />
              </details>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
