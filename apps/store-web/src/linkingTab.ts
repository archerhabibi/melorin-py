/** sessionStorage key: the landing entry point asks the dashboard to open on the linking tab (used once). */
export const LINKING_TAB_KEY = 'melorin.dashboard.tab';

/**
 * The Telegram bot's account hub opens the site with `#/auth/handoff?t=<single-use token>` and, when the person tapped
 * "link Google / e-mail", `&n=linking`. Returns null for any other hash. The destination is a closed set (never a free
 * path): anything but `n=linking` does not match, so a crafted link cannot steer the dashboard anywhere else.
 */
export function parseHandoffHash(hash: string): { token: string; toLinking: boolean } | null {
  const m = /^#\/auth\/handoff\?t=([\w-]+)(?:&n=(linking))?$/.exec(hash);
  return m ? { token: m[1], toLinking: m[2] === 'linking' } : null;
}
