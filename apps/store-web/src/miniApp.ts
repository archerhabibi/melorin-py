/** Pure helpers of the account pop-up (Telegram Mini App served at /tg/). Kept apart from the React view so they are easy to test. */

export type Identity = { provider?: string; label?: string };
export type MethodRow = { provider: 'telegram' | 'google' | 'email'; name: string; linked: boolean; label: string };

const NAMES = { telegram: 'تلگرام', google: 'Google', email: 'ایمیل' } as const;

/** The store id the bot put in the pop-up URL (`/tg/?s=<uuid>`); anything that is not a plain uuid is ignored. */
export function storeIdFromSearch(search: string): string | null {
  const v = new URLSearchParams(search).get('s') || '';
  return /^[0-9a-fA-F-]{32,36}$/.test(v) ? v : null;
}

/** One row per login method, in a fixed order. Telegram is always linked: this pop-up was opened from that very chat. */
export function methodRows(identities: Identity[] | null | undefined): MethodRow[] {
  const by = new Map<string, Identity>();
  for (const i of identities || []) if (i.provider && !by.has(i.provider)) by.set(i.provider, i);
  return (['telegram', 'google', 'email'] as const).map((provider) => {
    const i = by.get(provider);
    return { provider, name: NAMES[provider], linked: provider === 'telegram' || !!i, label: i?.label || '' };
  });
}

/** True while Google or e-mail is still missing (so the pop-up has something to offer). */
export function hasMissing(rows: MethodRow[]): boolean {
  return rows.some((r) => !r.linked);
}

/** Only an https link is ever handed to Telegram's openLink (the hand-off URL comes from Core, but never trust a scheme blindly). */
export function safeOpenUrl(url: unknown): string | null {
  return typeof url === 'string' && /^https:\/\/[^\s/]+/.test(url) ? url : null;
}
