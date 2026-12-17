const WINDOW_GAP = 8; // pixels kept to the button above and to the window edges

/**
 * Put a popover just under its button, its right edge on the button's, moved inwards when it would leave the window.
 * @param button - what was clicked.
 * @param popover - the fixed-position element to move.
 * @param width - the popover's width in pixels, the same as its width class.
 */
export function placeUnder(button: HTMLElement, popover: HTMLElement, width: number) {
  const anchor = button.getBoundingClientRect();
  const left = Math.min(Math.max(anchor.right - width, WINDOW_GAP), window.innerWidth - width - WINDOW_GAP);
  popover.style.left = `${left}px`;
  popover.style.top = `${anchor.bottom + WINDOW_GAP}px`;
}
