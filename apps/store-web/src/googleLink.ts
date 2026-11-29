/** One place that knows what the API can answer when a customer links a Google account, so every screen reacts the same way
 *  (the bot's «🌐 حساب من در سایت» button lands here first). Core decides everything; this only classifies the answer. */

export type GoogleLinkResult =
  | { kind: 'linked'; merged: boolean } // Google is now one of this account's logins (merged: it already held a shop account that was folded in)
  | { kind: 'confirm'; operationId: string } // the Google account belongs to another profile: only the customer may confirm both are theirs
  | { kind: 'relogin' } // the empty account that was signed in got folded into the real one: its session ended
  | { kind: 'error'; message: string };

type Fetcher = (path: string, init?: RequestInit) => Promise<Response>;

const JSON_HEADERS = { 'Content-Type': 'application/json' };
const FALLBACK = 'اتصال Google ناموفق بود؛ دوباره تلاش کنید.';

type Body = {
  ok?: boolean;
  outcome?: string;
  error?: { code?: string; message?: string; details?: { operation_id?: string } };
} | null;

/** Pure: what a link answer means. `status` is the HTTP status, `body` the parsed JSON (or null). */
export function classifyGoogleLink(status: number, body: Body): GoogleLinkResult {
  if (status >= 200 && status < 300) return { kind: 'linked', merged: body?.outcome === 'merged' };
  const e = body?.error;
  const op = e?.details?.operation_id;
  // Both codes carry the operation to confirm: IDENTITY_IN_USE (identity layer) and IDENTITY_LINK_REVIEW (Google conflict)
  if ((e?.code === 'IDENTITY_IN_USE' || e?.code === 'IDENTITY_LINK_REVIEW') && op)
    return { kind: 'confirm', operationId: op };
  if (e?.code === 'IDENTITY_MERGED') return { kind: 'relogin' };
  return { kind: 'error', message: e?.message || FALLBACK };
}

async function json(r: Response): Promise<Body> {
  return r.json().catch(() => null);
}

/** Sends the verified Google credential to Core and classifies the answer. */
export async function linkGoogle(coreFetch: Fetcher, idToken: string): Promise<GoogleLinkResult> {
  const r = await coreFetch('/api/v1/identity/link/google', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ id_token: idToken }),
  });
  return classifyGoogleLink(r.status, await json(r));
}

export type ConfirmResult =
  | { kind: 'done'; consolidation: 'none' | 'requested' | 'running' } // profiles are one; wallets follow (automatically, or on request)
  | { kind: 'choose-telegram' } // both profiles have an active Telegram: the linking tab asks which one stays
  | { kind: 'error'; message: string };

/** Pure: what a confirm answer means. */
export function classifyConfirm(
  status: number,
  body: (Body & { consolidation_required?: boolean; consolidation?: unknown }) | null,
): ConfirmResult {
  if (status >= 200 && status < 300) {
    if (body?.consolidation) return { kind: 'done', consolidation: 'running' };
    return { kind: 'done', consolidation: body?.consolidation_required ? 'requested' : 'none' };
  }
  if (body?.error?.code === 'TELEGRAM_CHOICE_REQUIRED') return { kind: 'choose-telegram' };
  return { kind: 'error', message: body?.error?.message || 'عملیات ناموفق بود؛ دوباره تلاش کنید.' };
}

export async function confirmGoogleConflict(coreFetch: Fetcher, operationId: string): Promise<ConfirmResult> {
  const r = await coreFetch('/api/v1/identity/link/confirm', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ operation_id: operationId }),
  });
  return classifyConfirm(r.status, await json(r));
}

export async function rejectGoogleConflict(coreFetch: Fetcher, operationId: string): Promise<boolean> {
  const r = await coreFetch('/api/v1/identity/link/reject', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ operation_id: operationId }),
  });
  return r.ok;
}

/** The one sentence every screen shows after a successful link, so the dialog, the profile card and the linking tab never disagree. */
export function googleLinkedNotice(info: { merged: boolean; consolidation?: string }): string {
  if (info.consolidation === 'requested')
    return 'حساب‌ها یکی شدند؛ برای یکی‌شدن موجودی‌ها در «اتصال حساب‌ها» درخواست یکپارچه‌سازی بدهید.';
  return info.merged ? 'حساب Google متصل شد و حساب قبلی‌تان با این حساب یکی شد.' : 'حساب Google متصل شد.';
}
