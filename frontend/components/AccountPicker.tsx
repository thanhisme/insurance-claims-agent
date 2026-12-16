import type { Account } from "@/lib/types";

/** Choose who you are. A development stand-in for signing in. */
export function AccountPicker({
  accounts,
  value,
  onChange,
}: {
  accounts: Account[];
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <label>
      Signed in as
      <select value={value} onChange={(event) => onChange(event.target.value)}>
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
