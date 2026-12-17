"use client";

/**
 * A script that runs while the browser parses the server's HTML, before anything is painted.
 * React warns about a <script> it renders in the browser and would not run it, so there it is marked as plain text.
 * @param html - the script's source; only constants written in this app, never anything a person typed.
 */
export function InlineScript({ html }: { html: string }) {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
