// Screens switch tabs with replaceState (no history entry), which fires no event. Whoever follows the current screen
// (the help panel) listens to this event as well as to `hashchange`.
export const LOCATION_EVENT = 'melorin:location';

/** Replace the hash (`#/payments?tab=sms`) without adding a history entry, and tell the listeners. */
export function replaceHash(hash: string) {
  window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}${hash}`);
  window.dispatchEvent(new Event(LOCATION_EVENT));
}
