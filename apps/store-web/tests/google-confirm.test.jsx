import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import GoogleConfirm from '../src/GoogleConfirm.tsx';

const json = (status, body) => new Response(JSON.stringify(body), { status });
const PENDING = { google: { email: 'ali@gmail.com', name: 'Ali G' }, telegram: { name: 'Ali', username: 'ali_tg' } };

function setup(routes) {
  const calls = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, init) => {
      const path = String(url).replace('http://api', '');
      calls.push([init?.method || 'GET', path, init?.credentials]);
      const r = routes[path];
      return typeof r === 'function' ? r() : r;
    }),
  );
  const props = { onConfirmed: vi.fn(), onDeclined: vi.fn(), onExpired: vi.fn() };
  render(<GoogleConfirm base="http://api" {...props} />);
  return { calls, ...props };
}
afterEach(() => vi.unstubAllGlobals());

describe('first link of a Google account (one confirmation naming both accounts)', () => {
  it('shows BOTH accounts before anything is linked', async () => {
    const { calls } = setup({ '/api/v1/auth/google/pending': () => json(200, PENDING) });
    expect(await screen.findByRole('alertdialog', { name: 'تأیید اتصال Google' })).toBeInTheDocument();
    expect(screen.getByText('ali@gmail.com')).toBeInTheDocument();
    expect(screen.getByText('Ali')).toBeInTheDocument();
    expect(screen.getByText('@ali_tg')).toBeInTheDocument();
    expect(calls).toEqual([['GET', '/api/v1/auth/google/pending', 'include']]); // nothing was linked by merely looking
  });

  it('confirming links through Core (cookie-bound) and hands the session to the page', async () => {
    const pair = { access_token: 'at', channel: 'site' };
    const { onConfirmed, calls } = setup({
      '/api/v1/auth/google/pending': () => json(200, PENDING),
      '/api/v1/auth/google/confirm': () => json(200, pair),
    });
    await userEvent.click(await screen.findByRole('button', { name: /بله، این حساب‌ها مال من است/ }));
    await waitFor(() => expect(onConfirmed).toHaveBeenCalledWith(pair));
    expect(calls[1]).toEqual(['POST', '/api/v1/auth/google/confirm', 'include']);
  });

  it('«not mine» drops the pending link and leaves the visitor a guest', async () => {
    const { onDeclined, onConfirmed, calls } = setup({
      '/api/v1/auth/google/pending': () => json(200, PENDING),
      '/api/v1/auth/google/cancel': () => json(200, { ok: true }),
    });
    await userEvent.click(await screen.findByRole('button', { name: 'این حساب مال من نیست' }));
    await waitFor(() => expect(onDeclined).toHaveBeenCalled());
    expect(onConfirmed).not.toHaveBeenCalled();
    expect(calls.map((c) => c[1])).not.toContain('/api/v1/auth/google/confirm');
  });

  it('an expired confirmation is reported with Core’s own message, never as a silent failure', async () => {
    const { onExpired } = setup({
      '/api/v1/auth/google/pending': () =>
        json(410, { error: { code: 'GOOGLE_CONFIRM_EXPIRED', message: 'زمان تأیید به پایان رسیده است' } }),
    });
    await waitFor(() => expect(onExpired).toHaveBeenCalledWith('زمان تأیید به پایان رسیده است'));
  });

  it('a conflict found at confirm time shows Core’s message in place and lets the person retry or decline', async () => {
    const { onConfirmed } = setup({
      '/api/v1/auth/google/pending': () => json(200, PENDING),
      '/api/v1/auth/google/confirm': () =>
        json(409, { error: { code: 'IDENTITY_LINK_REVIEW', message: 'برای بررسی ثبت شد' } }),
    });
    await userEvent.click(await screen.findByRole('button', { name: /بله، این حساب‌ها مال من است/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('برای بررسی ثبت شد');
    expect(onConfirmed).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'این حساب مال من نیست' })).toBeEnabled();
  });
});
