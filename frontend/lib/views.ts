import type { View } from "@/lib/types";

/** The two screens of the workspace, with what each is for in the words of the person using it. */
export const VIEWS = [
  {
    id: "claims",
    label: "Work queue",
    description: "Every claim you can see, grouped by where it stands. Open one to read it, let the agent assess it and decide what is waiting for you.",
  },
  {
    id: "dashboard",
    label: "Reports",
    description: "How claims are being handled: outcomes, what is waiting for approval and what the AI costs, for the claims your account may see.",
  },
] as const satisfies readonly { id: View; label: string; description: string }[];
