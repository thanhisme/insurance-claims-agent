import type { Account } from "@/lib/types";

/** Choose who you are. A development stand-in for signing in. */
export function AccountPicker({ accounts, value, onChange }: { accounts: Account[]; value: string; onChange: (id: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      Signed in as
      <select className="field" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">choose an account</option>
        {accounts.map((account) => (
          <option key={account.user_id} value={account.user_id}>
            {account.user_id} · {account.full_name} ({account.role})
          </option>
        ))}
      </select>
    </label>
  );
}
