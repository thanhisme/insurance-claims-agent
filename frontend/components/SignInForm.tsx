import type { SupabaseClient } from "@supabase/supabase-js";
import { useState, type FormEvent } from "react";

/** Email and password form. There is no sign-up: an administrator creates the accounts. */
export function SignInForm({ client }: { client: SupabaseClient }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    const { error } = await client.auth.signInWithPassword({ email, password });
    // On success the session listener replaces this form.
    if (error) {
      setProblem(error.message);
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto flex max-w-sm flex-col gap-4 px-5 py-24">
      <h1 className="text-lg font-semibold">Claims agent</h1>
      <form className="flex flex-col gap-3" onSubmit={submit}>
        <label className="flex flex-col gap-1 text-sm">
          Email
          <input className="field" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Password
          <input className="field" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {problem && (
          <p role="alert" className="rounded-lg bg-red-100 px-3 py-2 text-sm text-red-800 dark:bg-red-950 dark:text-red-300">
            {problem}
          </p>
        )}
        <button className="btn btn-primary" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
