/** sessionStorage key: the landing entry point asks the dashboard to open on the linking tab (used once). */
export const LINKING_TAB_KEY = 'melorin.dashboard.tab';

/**
 * The Telegram bot's account hub opens the site with `#/auth/handoff?t=<single-use token>` and, when the person tapped
 * "link Google / e-mail", `&n=linking`; the account pop-up (Telegram Mini App) sends `&n=google` to land straight on the
 * "connect Google" card in the system browser. Returns null for any other hash. The destination is a closed set (never a free
 * path): anything but `n=linking|google` does not match, so a crafted link cannot steer the dashboard anywhere else.
 */
export type HandoffDest = 'dashboard' | 'linking' | 'google';

export function parseHandoffHash(hash: string): { token: string; toLinking: boolean; dest: HandoffDest } | null {
  const m = /^#\/auth\/handoff\?t=([\w-]+)(?:&n=(linking|google))?$/.exec(hash);
  if (!m) return null;
  const dest: HandoffDest = m[2] === 'linking' || m[2] === 'google' ? m[2] : 'dashboard';
  return { token: m[1], toLinking: dest === 'linking', dest };
}
