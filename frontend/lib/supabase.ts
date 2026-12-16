import { createClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
// The publishable key is meant to be public; the secret key must never be put here.
const publishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

// Failing the build is better than shipping a site whose sign-in is half set up.
if (Boolean(url) !== Boolean(publishableKey)) {
  throw new Error("Set both NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, or neither.");
}

/** The sign-in client; null when not configured, and then the development account picker is used. */
export const supabase = url && publishableKey ? createClient(url, publishableKey) : null;
