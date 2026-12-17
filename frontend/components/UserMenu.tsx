"use client";

import { useId } from "react";

import { ThemeToggle } from "@/components/ThemeToggle";
import { placeUnder } from "@/lib/placeUnder";

const MENU_WIDTH = 256; // pixels, the same as the w-64 class of the menu

/**
 * The header's dropdown: who is signed in, the colour theme and signing out.
 * @param label - the text of the button that opens the menu.
 * @param onSignOut - sign out of this browser; leave out where nobody signed in.
 */
export function UserMenu({ label, onSignOut }: { label: string; onSignOut?: () => void }) {
  const id = useId();
  return (
    <>
      <button
        className="btn flex items-center gap-2"
        popoverTarget={id}
        onClick={(event) => placeUnder(event.currentTarget, event.currentTarget.nextElementSibling as HTMLElement, MENU_WIDTH)}
      >
        {label}
        <span aria-hidden="true" className="text-xs text-zinc-500">
          ▾
        </span>
      </button>
      {/* A popover, so the browser closes it on Escape or a click elsewhere. */}
      <div
        id={id}
        popover="auto"
        className="fixed inset-auto m-0 w-64 rounded-lg border border-zinc-200 bg-white p-2 text-sm text-zinc-900 shadow-lg dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
      >
        <ThemeToggle />
        {onSignOut && (
          <button
            className="mt-2 w-full cursor-pointer border-t border-zinc-200 px-1 pt-2 text-right hover:text-blue-600 dark:border-zinc-700 dark:hover:text-blue-400"
            onClick={onSignOut}
          >
            Sign out
          </button>
        )}
      </div>
    </>
  );
}
