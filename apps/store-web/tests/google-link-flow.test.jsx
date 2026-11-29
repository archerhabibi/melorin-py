import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

// Google's own button is an iframe: here it is a plain button that hands a credential to the flow.
vi.mock('../src/GoogleSignIn.tsx', async () => {
  const React = await import('react');
  return {
    GoogleSignInButton: ({ onCredential }) =>
      React.createElement('button', { onClick: () => onCredential('tok') }, 'Google'),
  };
});
import GoogleLinkFlow from '../src/GoogleLinkFlow.tsx';

const err = (code, extra = {}) => ({ error: { code, message: `m:${code}`, ...extra } });
const answer = (status, body) => new Response(JSON.stringify(body), { status });

function setup(routes) {
  const seen = [];
  const coreFetch = vi.fn(async (path, init) => {
    seen.push([path, JSON.parse(init.body)]);
    const r = routes[path];
    return typeof r === 'function' ? r() : r;
  });
  const props = { onLinked: vi.fn(), onRelogin: vi.fn(), onRejected: vi.fn() };
  render(<GoogleLinkFlow coreFetch={coreFetch} intro="intro" {...props} />);
  return { seen, ...props };
}
const tap = () => userEvent.click(screen.getByRole('button', { name: 'Google' }));
// a function: a Response body can be read once, every call needs a fresh one
const conflict = () => answer(409, err('IDENTITY_LINK_REVIEW', { details: { operation_id: 'op-1' } }));

describe('the one Google link flow (bot landing dialog and profile card)', () => {
  it('a plain link finishes in one tap, and says when an existing shop account was folded in', async () => {
    const { onLinked, seen } = setup({ '/api/v1/identity/link/google': answer(200, { ok: true, outcome: 'merged' }) });
    await tap();
    await waitFor(() => expect(onLinked).toHaveBeenCalledWith({ merged: true }));
    expect(seen).toEqual([['/api/v1/identity/link/google', { id_token: 'tok' }]]);
  });

  it('a Google that already has a shop profile asks «both yours?» in place; confirming folds them and reports the wallet follow-up', async () => {
    const { onLinked, seen } = setup({
      '/api/v1/identity/link/google': conflict,
      '/api/v1/identity/link/confirm': answer(200, { consolidation_required: true }),
    });
    await tap();
    expect(await screen.findByRole('alertdialog', { name: 'تأیید اتصال دو حساب' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Google' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /بله، هر دو حساب مال من است/ }));
    await waitFor(() => expect(onLinked).toHaveBeenCalledWith({ merged: true, consolidation: 'requested' }));
    expect(seen[1]).toEqual(['/api/v1/identity/link/confirm', { operation_id: 'op-1' }]);
  });

  it('«not mine» rejects the operation, goes back to the Google step and tells the host', async () => {
    const { onRejected, onLinked, seen } = setup({
      '/api/v1/identity/link/google': conflict,
      '/api/v1/identity/link/reject': answer(200, { ok: true }),
    });
    await tap();
    await userEvent.click(await screen.findByRole('button', { name: /نه، مال من نیست/ }));
    await waitFor(() => expect(onRejected).toHaveBeenCalled());
    expect(seen[1]).toEqual(['/api/v1/identity/link/reject', { operation_id: 'op-1' }]);
    expect(await screen.findByRole('button', { name: 'Google' })).toBeInTheDocument();
    expect(onLinked).not.toHaveBeenCalled();
  });

  it('when the empty account that was signed in is folded away, the same credential signs the person in again', async () => {
    const { onRelogin, onLinked } = setup({ '/api/v1/identity/link/google': answer(409, err('IDENTITY_MERGED')) });
    await tap();
    await waitFor(() => expect(onRelogin).toHaveBeenCalledWith('tok'));
    expect(onLinked).not.toHaveBeenCalled();
  });

  it('shows the server message and keeps the Google button when linking fails', async () => {
    const { onLinked } = setup({ '/api/v1/identity/link/google': answer(401, err('GOOGLE_NONCE_INVALID')) });
    await tap();
    expect(await screen.findByRole('alert')).toHaveTextContent('m:GOOGLE_NONCE_INVALID');
    expect(screen.getByRole('button', { name: 'Google' })).toBeInTheDocument();
    expect(onLinked).not.toHaveBeenCalled();
  });

  it('two active Telegram accounts: the choice is made in the linking tab, and the confirm step stays', async () => {
    setup({
      '/api/v1/identity/link/google': conflict,
      '/api/v1/identity/link/confirm': answer(409, err('TELEGRAM_CHOICE_REQUIRED')),
    });
    await tap();
    await userEvent.click(await screen.findByRole('button', { name: /بله، هر دو حساب مال من است/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('اتصال حساب‌ها');
    expect(screen.getByRole('alertdialog')).toBeInTheDocument();
  });

  it('a network failure is reported, not swallowed', async () => {
    const coreFetch = vi.fn(async () => {
      throw new Error('offline');
    });
    render(<GoogleLinkFlow coreFetch={coreFetch} intro="intro" onLinked={vi.fn()} onRelogin={vi.fn()} />);
    await tap();
    expect(await screen.findByRole('alert')).toHaveTextContent('ارتباط با سرور برقرار نشد');
  });
});
