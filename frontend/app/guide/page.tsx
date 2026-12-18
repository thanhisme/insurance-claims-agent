import type { Metadata } from "next";
import Link from "next/link";

import { STATUS_HELP, STATUS_ORDER } from "@/components/statusStyles";
import { STATUS_LABELS } from "@/lib/format";
import { VIEWS } from "@/lib/views";

export const metadata: Metadata = {
  title: "User guide · Claims agent",
  description: "What the claims agent does, how to use it and which sample accounts to sign in with",
};

// Set only when whoever runs the app wants every visitor to be able to sign in with the demo account.
// The other sample accounts keep their passwords private.
const DEMO_ACCOUNT_PASSWORD = process.env.NEXT_PUBLIC_DEMO_ACCOUNT_PASSWORD;

const TOUR = [
  "Sign in with the demo account or another sample account. A manager sees every claim, so start there.",
  "On the Work queue, choose the New card and open a claim.",
  "Press Run agent and watch each step as it happens.",
  "Read the outcome, then open the Clauses tab to see which policy clauses it rests on.",
  "If the claim now needs approval, approve it, change the amount or reject it on the Claim tab.",
  "Open Reports to see the figures move.",
];

// The roles, limits and names below repeat the sample accounts and the approval rules of the server.
const ROLES = [
  { role: "Junior adjuster", sees: "Claims assigned to them and unassigned ones", approves: "Up to 20,000,000 VND" },
  { role: "Senior adjuster", sees: "Claims assigned to them and unassigned ones", approves: "Up to 50,000,000 VND" },
  { role: "Manager", sees: "All claims", approves: "Any amount, including total losses" },
  { role: "Customer", sees: "Only their own claims and where each stands", approves: "Nothing" },
];

const DEMO_ACCOUNT = { email: "demo@claims.example.com", name: "Demo Manager", role: "Manager" };

const SAMPLE_ACCOUNTS = [
  DEMO_ACCOUNT,
  { email: "a03@claims.example.com", name: "Nguyen Thu Hang", role: "Manager" },
  { email: "a02@claims.example.com", name: "Pham Quoc Viet", role: "Senior adjuster" },
  { email: "a05@claims.example.com", name: "Do Hai Long", role: "Senior adjuster" },
  { email: "a01@claims.example.com", name: "Le Minh Tam", role: "Junior adjuster" },
  { email: "a04@claims.example.com", name: "Tran Bao Ngoc", role: "Junior adjuster" },
];

const GOOD_TO_KNOW = [
  "This is a demonstration with made-up data. No real money is paid.",
  "The AI can be wrong. Check the cited clauses before you approve anything.",
  "Everyone using the sample accounts shares the same data, so a claim someone else handled is no longer New.",
  "The AI service has a usage limit. If a run fails, try again later.",
];

/** One titled block of the guide. */
function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card">
      <h2 className="mb-3 text-base font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** A small table that scrolls sideways on a narrow screen instead of squeezing its words. */
function Table({ headings, rows }: { headings: string[]; rows: string[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        <thead className="text-xs text-zinc-500">
          <tr>
            {headings.map((heading) => (
              <th key={heading} className="py-1 pr-4 font-medium">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[0]} className="border-t border-zinc-200 align-top dark:border-zinc-800">
              {row.map((cell) => (
                <td key={cell} className="py-1.5 pr-4">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The user guide, readable without signing in. */
export default function GuidePage() {
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-5 py-10 leading-relaxed">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-xl">
          <h1 className="text-2xl font-semibold">Claims agent: user guide</h1>
          <p className="mt-2 text-zinc-600 dark:text-zinc-400">
            Claims agent helps a motor insurance team handle claims. An AI agent reads each claim, checks it against the
            policy and the company&apos;s rules, and proposes what to do. People stay in charge: larger payments wait
            for a person to approve them.
          </p>
        </div>
        <Link href="/" className="btn btn-primary">
          Open the app
        </Link>
      </header>

      <Section title="Try it in five minutes">
        <ol className="list-decimal space-y-1.5 pl-5">
          {TOUR.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </Section>

      <Section title="Sample accounts">
        <Table headings={["Email", "Name", "Role"]} rows={SAMPLE_ACCOUNTS.map((a) => [a.email, a.name, a.role])} />
        <p className="mt-3">
          {DEMO_ACCOUNT_PASSWORD ? (
            <>
              Password of {DEMO_ACCOUNT.email}:{" "}
              <code className="rounded bg-zinc-100 px-1.5 py-0.5 dark:bg-zinc-800">{DEMO_ACCOUNT_PASSWORD}</code>. For the other accounts,
              ask the person who shared this app with you.
            </>
          ) : (
            "For the passwords, ask the person who shared this app with you."
          )}
        </p>
      </Section>

      <Section title="The screens">
        <dl className="space-y-2">
          {VIEWS.map((view) => (
            <div key={view.id}>
              <dt className="font-medium">{view.label}</dt>
              <dd className="text-zinc-600 dark:text-zinc-400">{view.description}</dd>
            </div>
          ))}
          <div>
            <dt className="font-medium">Assistant</dt>
            <dd className="text-zinc-600 dark:text-zinc-400">
              The chat bubble button at the top. It answers questions about your claims and filters lists. It cannot
              approve, pay or change anything.
            </dd>
          </div>
        </dl>
      </Section>

      <Section title="What each status means">
        <Table headings={["Status", "Meaning"]} rows={STATUS_ORDER.map((s) => [STATUS_LABELS[s], STATUS_HELP[s]])} />
      </Section>

      <Section title="Who can do what">
        <Table headings={["Role", "Sees", "Can approve"]} rows={ROLES.map((r) => [r.role, r.sees, r.approves])} />
        <p className="mt-3">
          A payout of 5,000,000 VND or less with no warning signs can be approved automatically. A claim flagged as
          possible fraud cannot be paid; a manager can reject it.
        </p>
      </Section>

      <Section title="Good to know">
        <ul className="list-disc space-y-1.5 pl-5">
          {GOOD_TO_KNOW.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </Section>
    </main>
  );
}
