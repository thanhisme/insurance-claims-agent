"use client";

import { PickerApp } from "@/components/PickerApp";
import { SignedInApp } from "@/components/SignedInApp";
import { supabase } from "@/lib/supabase";

/** The single page: with sign-in set up people sign in, otherwise development picks an account. */
export default function Home() {
  return supabase ? <SignedInApp client={supabase} /> : <PickerApp />;
}
