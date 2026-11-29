/** sessionStorage key: the landing entry point asks the dashboard to open on the linking tab (used once). */
export const LINKING_TAB_KEY = 'melorin.dashboard.tab';

/**
 * Fallback only (Google's redirect flow not set up in the admin panel): the bot's account button then opens the site with
 * `#/auth/handoff?t=<single-use token>`, which signs the Telegram user in directly. There is ONE destination (the dashboard), so a
 * crafted link cannot steer anywhere: anything but this exact shape returns null.
 */
export function parseHandoffHash(hash: string): { token: string } | null {
  const m = /^#\/auth\/handoff\?t=([\w-]+)$/.exec(hash);
  return m ? { token: m[1] } : null;
}
