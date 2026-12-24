/**
 * Checked by `tsc`, never run: the answers of the API must fit the shapes in `types.ts`.
 * `api-schema.d.ts` is made from the API's OpenAPI description (`npm run schema`, from `openapi.json`, which a backend test keeps current).
 * A field that the web app reads but the API no longer sends, a renamed field or a changed type turns a line below into a type error.
 * A list of fixed words in `types.ts` (such as a claim's status) is compared as plain text, because the API describes it as text.
 */
import type { components } from "./api-schema";
import type {
  Account,
  AuditEvent,
  CitedClause,
  ClaimDetails,
  ClaimSummary,
  CopilotReply,
  DayUsage,
  Decision,
  EvidenceRecord,
  MyClaim,
  MyClaims,
  Payment,
  Proposal,
  RetrievedClause,
  RunResult,
  RunTotals,
  ShownClaims,
  TokenUse,
  ToolCall,
} from "./types";

type Schemas = components["schemas"];

/** The same shape with every fixed list of words turned into plain text. */
type Widen<T> = T extends string
  ? string
  : T extends readonly (infer Item)[]
    ? Widen<Item>[]
    : T extends object
      ? { [Key in keyof T]: Widen<T[Key]> }
      : T;

/** What the API really sends: it writes every field of an answer, also the ones that have a default, so none is optional. */
type Present<T> = T extends readonly (infer Item)[]
  ? Present<Item>[]
  : T extends object
    ? { [Key in keyof T]-?: Present<T[Key]> }
    : T;

/** True when what the API sends can be used wherever the web app expects `Expected`. */
type Fits<Sent, Expected> = [Present<Sent>] extends [Widen<Expected>] ? true : false;
type MustBeTrue<Check extends true> = Check;

export type ApiContract = [
  MustBeTrue<Fits<Schemas["AccountOut"], Account>>,
  MustBeTrue<Fits<Schemas["MyClaimOut"], MyClaim>>,
  MustBeTrue<Fits<Schemas["MyClaimsOut"], MyClaims>>,
  MustBeTrue<Fits<Schemas["ClaimDetailsOut"], ClaimDetails>>,
  MustBeTrue<Fits<Schemas["ClaimSummaryOut"], ClaimSummary>>,
  MustBeTrue<Fits<Schemas["CitedClauseOut"], CitedClause>>,
  MustBeTrue<Fits<Schemas["RetrievedClauseOut"], RetrievedClause>>,
  MustBeTrue<Fits<Schemas["EvidenceRecordOut"], EvidenceRecord>>,
  MustBeTrue<Fits<Schemas["TokenUseOut"], TokenUse>>,
  MustBeTrue<Fits<Schemas["ToolCallOut"], ToolCall>>,
  MustBeTrue<Fits<Schemas["ProposalOut"], Proposal>>,
  MustBeTrue<Fits<Schemas["TraceSummaryOut"], RunTotals>>,
  MustBeTrue<Fits<Schemas["RunResultOut"], RunResult>>,
  MustBeTrue<Fits<Schemas["PaymentOut"], Payment>>,
  MustBeTrue<Fits<Schemas["DecisionOut"], Decision>>,
  MustBeTrue<Fits<Schemas["EventOut"], AuditEvent>>,
  MustBeTrue<Fits<Schemas["DayUsageOut"], DayUsage>>,
  MustBeTrue<Fits<Schemas["ShownClaimsOut"], ShownClaims>>,
  MustBeTrue<Fits<Schemas["CopilotReplyOut"], CopilotReply>>,
];
