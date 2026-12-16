import type { SupabaseClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

import { SignInForm } from "@/components/SignInForm";
import { Workspace } from "@/components/Workspace";
import * as api from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { Account } from "@/lib/types";
import { useSignedInUser } from "@/lib/useSignedInUser";

/** The app behind a real sign-in: the form when signed out, else the workspace of the account the server names. */
export function SignedInApp({ client }: { client: SupabaseClient }) {
  const userId = useSignedInUser(client);
  const [answer, setAnswer] = useState<{ userId: string; account?: Account; problem?: string } | null>(null);

  useEffect(() => {
    if (!userId) return;
    api
      .getSignedInAccount()
      .then((account) => setAnswer({ userId, account }))
      .catch((caught) => setAnswer({ userId, problem: describeError(caught) }));
  }, [userId]);

  // "local" signs out this browser only, not the person's other devices.
  const signOut = () => {
    setAnswer(null);
    void client.auth.signOut({ scope: "local" });
  };

  if (userId === null) return <SignInForm client={client} />;
  // An answer about an earlier user is never used.
  if (!userId || answer?.userId !== userId) return <p className="py-24 text-center text-zinc-500">Loading…</p>;

  if (!answer.account) {
    return (
      <main className="mx-auto flex max-w-sm flex-col gap-4 px-5 py-24 text-center">
        <p role="alert">{answer.problem}</p>
        <button className="btn" onClick={signOut}>
          Sign out
        </button>
      </main>
    );
  }

  const { user_id: accountId, full_name: name, role } = answer.account;
  return (
    <Workspace
      key={accountId}
      accountId={accountId}
      identity={
        <div className="flex items-center gap-3 text-sm">
          <span>
            {name} ({role})
          </span>
          <button className="btn" onClick={signOut}>
            Sign out
          </button>
        </div>
      }
    />
  );
}
