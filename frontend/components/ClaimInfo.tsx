import { formatVnd } from "@/lib/format";
import type { ClaimSummary } from "@/lib/types";

/** What was submitted: the customer's account of the incident and the facts that came with it. */
export function ClaimInfo({ claim }: { claim: ClaimSummary }) {
  const details = claim.details;
  const rows: [string, string][] = [
    ["Incident date", details.incident_date],
    ["Reported", details.reported_date],
    ["Policy", details.policy_id],
    ["Parts", formatVnd(details.repair_parts_amount)],
    ["Labor", formatVnd(details.repair_labor_amount)],
    ["Repair quote", formatVnd(claim.repair_quote_amount)],
    ["Garage", details.repair_garage || "–"],
    ["Police report", details.police_report_number || "none"],
    ["Third party", details.third_party_involved ? "involved" : "none"],
    ["Licence valid until", details.driver_license_valid_until],
    ["Alcohol", details.driver_alcohol_involved ? "involved" : "none"],
    ["Vehicle used for", details.vehicle_used_for],
  ];
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">{claim.description}</p>
      <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-zinc-500">{label}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
