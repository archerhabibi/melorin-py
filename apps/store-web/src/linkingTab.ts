/** sessionStorage key: the landing entry point asks the dashboard to open on the linking tab (used once). */
export const LINKING_TAB_KEY = 'melorin.dashboard.tab';

/**
 * The Telegram bot's «🌐 حساب من در سایت» button opens the site with `#/auth/handoff?t=<single-use token>`: plain for the dashboard,
 * `&n=google` while Google is not linked yet (lands straight on the one-tap "connect Google" dialog), `&n=linking` for «✉️ افزودن ایمیل»
 * (the linked-accounts tab). Returns null for any other hash. The destination is a closed set (never a free
 * path): anything but `n=linking|google` does not match, so a crafted link cannot steer the dashboard anywhere else.
 */
export type HandoffDest = 'dashboard' | 'linking' | 'google';

export function parseHandoffHash(hash: string): { token: string; toLinking: boolean; dest: HandoffDest } | null {
  const m = /^#\/auth\/handoff\?t=([\w-]+)(?:&n=(linking|google))?$/.exec(hash);
  if (!m) return null;
  const dest: HandoffDest = m[2] === 'linking' || m[2] === 'google' ? m[2] : 'dashboard';
  return { token: m[1], toLinking: dest === 'linking', dest };
}
