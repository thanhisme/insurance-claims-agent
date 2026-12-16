import type { SupabaseClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

/**
 * Follow who is signed in to Supabase.
 * @param client - the sign-in client.
 * @returns undefined while the saved session is read, null when signed out, else the user's id.
 */
export function useSignedInUser(client: SupabaseClient): string | null | undefined {
  const [userId, setUserId] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    // Only the id is kept, so a renewed token does not reload the page's data.
    const { data } = client.auth.onAuthStateChange((_event, session) => setUserId(session?.user.id ?? null));
    return () => data.subscription.unsubscribe();
  }, [client]);
  return userId;
}
