import { useEffect, useState } from "react";

import { AccountPicker } from "@/components/AccountPicker";
import { UserMenu } from "@/components/UserMenu";
import { Workspace } from "@/components/Workspace";
import * as api from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { Account } from "@/lib/types";

const ACCOUNT_STORAGE_KEY = "claims-agent-account";

/** The app without sign-in, for local development: pick who you are from a list. */
export function PickerApp() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [accountId, setAccountId] = useState("");
  const [problem, setProblem] = useState("");

  useEffect(() => {
    api
      .listAccounts()
      .then((loaded) => {
        setAccounts(loaded);
        setAccountId(localStorage.getItem(ACCOUNT_STORAGE_KEY) ?? "");
      })
      .catch((caught) => setProblem(describeError(caught)));
  }, []);

  const choose = (id: string) => {
    localStorage.setItem(ACCOUNT_STORAGE_KEY, id);
    setAccountId(id);
  };

  return (
    <Workspace
      key={accountId}
      accountId={accountId}
      startupError={problem}
      identity={
        <div className="flex items-center gap-3">
          <AccountPicker accounts={accounts} value={accountId} onChange={choose} />
          <UserMenu label="Settings" />
        </div>
      }
    />
  );
}
