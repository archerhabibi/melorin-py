/**
 * The bot's «🌐 حساب من در سایت» button sends the browser to Google's "Choose an account" page; Google returns to Core
 * (`/api/v1/auth/google/callback`), and Core sends the browser back here in one of three ways:
 *
 *   /#/dashboard               Google proved the account: the session cookie is set and the site opens it;
 *   /#/auth/google-confirm     a Google account that is not linked yet: ONE confirmation (names both accounts) before linking;
 *   /?g=<reason>               anything else: the visitor stays a GUEST (the shop without an account) and is told why.
 */

export const GOOGLE_CONFIRM_HASH = '#/auth/google-confirm';

/** What a visitor reads when Google did not open an account. Always ends in "you can keep shopping as a guest". */
export const G_RETURN_MESSAGES: Record<string, string> = {
  denied: 'ورود با Google انجام نشد؛ فروشگاه را به‌صورت مهمان می‌بینید. برای ورود، دوباره از ربات تلگرام بزنید.',
  failed: 'ورود با Google ناموفق بود؛ فروشگاه را به‌صورت مهمان می‌بینید. دوباره از ربات تلگرام امتحان کنید.',
  expired: 'لینک ورود منقضی شده است؛ دوباره از ربات تلگرام بزنید. تا آن موقع فروشگاه را به‌صورت مهمان می‌بینید.',
  session_expired:
    'نشست ورود با Google منقضی شد؛ دوباره از ربات تلگرام بزنید. تا آن موقع فروشگاه را به‌صورت مهمان می‌بینید.',
  unreachable: 'اتصال به Google برقرار نشد؛ کمی بعد دوباره امتحان کنید. تا آن موقع فروشگاه را به‌صورت مهمان می‌بینید.',
  unavailable: 'ورود با Google فعلاً در دسترس نیست؛ فروشگاه را به‌صورت مهمان می‌بینید.',
  origin_mismatch: 'ورود با Google فعلاً در دسترس نیست؛ فروشگاه را به‌صورت مهمان می‌بینید.',
  registration_closed: 'ثبت‌نام جدید موقتاً بسته است؛ فروشگاه را به‌صورت مهمان می‌بینید.',
  account_disabled: 'حساب شما غیرفعال است. با پشتیبانی تماس بگیرید.',
  admin_use_panel: 'ورود ادمین فقط از پنل مدیریت انجام می‌شود.',
  review:
    'این حساب Google قبلاً به حساب دیگری وصل است. برای بررسی ثبت شد و تا تأیید، فروشگاه را به‌صورت مهمان می‌بینید.',
  merged: 'حساب‌های شما به‌طور خودکار یکی شدند؛ برای ورود یک بار دیگر از ربات تلگرام بزنید.',
};

export function googleReturnMessage(reason: string): string {
  return G_RETURN_MESSAGES[reason] || G_RETURN_MESSAGES.failed;
}

/** Reads and strips `?g=<reason>` from a query string. `rest` is what must stay in the address bar (null reason: no `g`). */
export function takeGoogleReturn(search: string): { reason: string | null; rest: string } {
  const q = new URLSearchParams(search);
  const reason = q.get('g');
  if (reason === null) return { reason: null, rest: search };
  q.delete('g');
  const rest = q.toString();
  return { reason: /^[a-z_]{1,32}$/.test(reason) ? reason : 'failed', rest: rest ? `?${rest}` : '' };
}

export type GooglePending = {
  google: { email: string; name: string };
  telegram: { name: string; username: string };
};
export type PendingError = { expired: boolean; message: string };

const JSON_HEADERS = { 'Content-Type': 'application/json' };

async function readError(r: Response): Promise<PendingError> {
  const body = await r.json().catch(() => null);
  return { expired: r.status === 410, message: body?.error?.message || 'ادامه ممکن نشد؛ دوباره از ربات تلگرام بزنید.' };
}

/** Who is waiting for the customer's confirmation (the pending link is held by Core in an HttpOnly cookie, not in the URL). */
export async function fetchGooglePending(base: string): Promise<GooglePending> {
  const r = await fetch(`${base}/api/v1/auth/google/pending`, { credentials: 'include', cache: 'no-store' });
  if (!r.ok) throw await readError(r);
  return r.json();
}

/** The customer confirmed: Core links the Google account and returns the session (the refresh cookie is set too). */
export async function confirmGoogleLink(base: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${base}/api/v1/auth/google/confirm`, {
    method: 'POST',
    credentials: 'include',
    headers: JSON_HEADERS,
    body: '{}',
  });
  if (!r.ok) throw await readError(r);
  return r.json();
}

/** «This is not my account»: drop the pending link. Best effort; the cookie also expires by itself in minutes. */
export async function cancelGoogleLink(base: string): Promise<void> {
  try {
    await fetch(`${base}/api/v1/auth/google/cancel`, {
      method: 'POST',
      credentials: 'include',
      headers: JSON_HEADERS,
      body: '{}',
    });
  } catch {
    /* offline: the pending link expires on its own */
  }
}
