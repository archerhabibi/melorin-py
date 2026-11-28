// MiniApp.tsx — the account pop-up that opens INSIDE Telegram (bot button -> web_app, served at /tg/).
// It signs itself in from Telegram's signed initData (no token in any URL), shows which logins are linked to this one account and
// hands the person to the system browser for the steps that need their own consent: Telegram's embedded browser cannot run
// Google sign-in (disallowed_useragent), so "connect Google" opens the store site already signed in, on the Google card.
import { useCallback, useEffect, useRef, useState } from 'react';
import { hasMissing, methodRows, safeOpenUrl, storeIdFromSearch, type Identity } from './miniApp.ts';

type TgWebApp = {
  initData: string;
  ready(): void;
  expand(): void;
  close(): void;
  openLink(url: string): void;
};

const base = (import.meta.env?.VITE_MELORIN_API_URL || window.location.origin).replace(/\/$/, '');

function loadTelegramScript(): Promise<TgWebApp | null> {
  const w = window as unknown as { Telegram?: { WebApp?: TgWebApp } };
  if (w.Telegram?.WebApp) return Promise.resolve(w.Telegram.WebApp);
  return new Promise((resolve) => {
    const s = document.createElement('script');
    s.src = 'https://telegram.org/js/telegram-web-app.js';
    s.onload = () => resolve(w.Telegram?.WebApp ?? null);
    s.onerror = () => resolve(null);
    document.head.appendChild(s);
  });
}

type Dest = 'dashboard' | 'linking' | 'google';

export default function MiniApp() {
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [busy, setBusy] = useState<Dest | ''>('');
  const [note, setNote] = useState('');
  const tg = useRef<TgWebApp | null>(null);
  const token = useRef('');
  const storeId = useRef<string | null>(storeIdFromSearch(window.location.search));

  const authed = useCallback(
    (path: string, init: RequestInit = {}) =>
      fetch(`${base}${path}`, {
        ...init,
        headers: {
          ...(init.headers || {}),
          Authorization: `Bearer ${token.current}`,
          'Content-Type': 'application/json',
        },
      }),
    [],
  );

  const refresh = useCallback(async () => {
    const r = await authed('/api/v1/identity/linked-accounts');
    if (r.ok) setIdentities(((await r.json()) as { identities?: Identity[] }).identities || []);
  }, [authed]);

  useEffect(() => {
    let alive = true;
    (async () => {
      const app = await loadTelegramScript();
      if (!app?.initData) return alive && setState('error'); // opened outside Telegram: there is nothing to sign in with
      tg.current = app;
      app.ready();
      app.expand();
      try {
        const r = await fetch(`${base}/api/v1/auth/telegram/webapp`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ init_data: app.initData, store_id: storeId.current }),
        });
        if (!r.ok) throw new Error(String(r.status));
        token.current = ((await r.json()) as { access_token: string }).access_token;
        await refresh();
        if (alive) setState('ready');
      } catch {
        if (alive) setState('error');
      }
    })();
    return () => {
      alive = false;
    };
  }, [refresh]);

  // Back from the browser: the pop-up is still open behind it, so re-read what got linked in the meantime.
  useEffect(() => {
    const onVisible = () => document.visibilityState === 'visible' && token.current && void refresh();
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [refresh]);

  async function go(next: Dest) {
    setBusy(next);
    setNote('');
    try {
      const r = await authed('/api/v1/me/web-handoff', {
        method: 'POST',
        body: JSON.stringify({ store_id: storeId.current, next }),
      });
      const url = r.ok ? safeOpenUrl(((await r.json()) as { url?: unknown }).url) : null;
      if (!url) throw new Error('handoff');
      tg.current?.openLink(url); // system browser: signed in already, straight onto the right card
    } catch {
      setNote('باز کردن مرورگر ناموفق بود؛ چند لحظه بعد دوباره امتحان کنید.');
    } finally {
      setBusy('');
    }
  }

  const rows = methodRows(identities);
  const missing = hasMissing(rows);
  const card = { background: 'var(--tg-theme-secondary-bg-color, #f1f5f9)', borderRadius: 14, padding: 14 } as const;
  const btn = (primary: boolean) =>
    ({
      width: '100%',
      padding: '13px 16px',
      borderRadius: 12,
      border: 0,
      fontSize: 15,
      fontWeight: 600,
      cursor: 'pointer',
      background: primary ? 'var(--tg-theme-button-color, #2563eb)' : 'transparent',
      color: primary ? 'var(--tg-theme-button-text-color, #fff)' : 'var(--tg-theme-link-color, #2563eb)',
    }) as const;

  return (
    <main
      dir="rtl"
      lang="fa"
      style={{
        minHeight: '100vh',
        boxSizing: 'border-box',
        padding: 16,
        display: 'grid',
        gap: 12,
        alignContent: 'start',
        background: 'var(--tg-theme-bg-color, #fff)',
        color: 'var(--tg-theme-text-color, #0f172a)',
      }}
    >
      <h1 style={{ fontSize: 18, margin: 0 }}>🔗 یک حساب، یک کیف پول</h1>
      {state === 'loading' && <p role="status">در حال آماده‌سازی…</p>}
      {state === 'error' && (
        <p role="alert" style={card}>
          این صفحه فقط از داخل ربات تلگرام باز می‌شود. به ربات برگردید و دوباره دکمهٔ اتصال را بزنید.
        </p>
      )}
      {state === 'ready' && (
        <>
          <p style={{ margin: 0, fontSize: 14, opacity: 0.8 }}>
            با اتصال Google یا ایمیل، موجودی و سفارش‌هایتان در ربات و سایت یکی می‌شود. اتصال فقط با تأیید خودتان انجام
            می‌شود.
          </p>
          <ul style={{ ...card, listStyle: 'none', margin: 0, display: 'grid', gap: 8 }}>
            {rows.map((r) => (
              <li key={r.provider} style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <span>
                  {r.linked ? '✅' : '▫️'} {r.name}
                </span>
                <span dir="ltr" style={{ opacity: 0.7, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {r.provider === 'telegram' ? 'همین چت' : r.linked ? r.label : 'متصل نیست'}
                </span>
              </li>
            ))}
          </ul>
          {rows.find((r) => r.provider === 'google' && !r.linked) && (
            <button type="button" style={btn(true)} disabled={!!busy} onClick={() => go('google')}>
              {busy === 'google' ? 'در حال باز کردن…' : 'اتصال Google (یک لمس)'}
            </button>
          )}
          {rows.find((r) => r.provider === 'email' && !r.linked) && (
            <button
              type="button"
              style={btn(!rows.find((r) => r.provider === 'google' && !r.linked))}
              disabled={!!busy}
              onClick={() => go('linking')}
            >
              {busy === 'linking' ? 'در حال باز کردن…' : 'اتصال ایمیل'}
            </button>
          )}
          {!missing && (
            <button type="button" style={btn(true)} disabled={!!busy} onClick={() => go('dashboard')}>
              باز کردن حساب در سایت
            </button>
          )}
          {missing && (
            <button type="button" style={btn(false)} disabled={!!busy} onClick={() => go('dashboard')}>
              فقط باز کردن حساب در سایت
            </button>
          )}
          {note && (
            <p
              role="alert"
              style={{ margin: 0, color: 'var(--tg-theme-destructive-text-color, #dc2626)', fontSize: 13 }}
            >
              {note}
            </p>
          )}
          <button type="button" style={btn(false)} onClick={() => tg.current?.close()}>
            بستن
          </button>
        </>
      )}
    </main>
  );
}
