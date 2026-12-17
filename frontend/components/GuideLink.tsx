import Link from "next/link";

import { HoverTip } from "@/components/HoverTip";

/** The header's way to the user guide; it opens in a new tab so work in progress stays on screen. */
export function GuideLink() {
  return (
    <div className="group relative">
      <Link href="/guide" target="_blank" className="btn block" aria-describedby="guide-help">
        Guide
      </Link>
      <HoverTip id="guide-help">How the app works and which sample accounts to use. Opens in a new tab.</HoverTip>
    </div>
  );
}
