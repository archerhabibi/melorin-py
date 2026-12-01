// The invitation page's help: reachable at every step (the invalid-link screen is where it is needed most), it explains the page
// in the invitee's words, and reading it never costs the invitee their set-up (the token is in the URL, the QR and the typed
// password only in this page's memory).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import AcceptInvite from '../src/features/auth/AcceptInvite.tsx';
import { getHelpState, resetHelpStore } from '../src/help/helpStore.ts';

const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
const BASE = 'http://core.test';
const HASH = '#/accept-invite?t=' + 'x'.repeat(30);
const GUIDE_TITLE = 'اولین ورود: پذیرش دعوت‌نامه';

function stubServer() {
  const calls = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, o = {}) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, '');
    calls.push(path);
    if (path.endsWith('/inspect'))
      return json({
        email: 'new@example.com',
        display_name: 'سارا',
        role: 'support',
        role_label: 'پشتیبانی',
        expires_at: '2026-11-15T00:00:00Z',
      });
    if (path.endsWith('/enroll'))
      return json({ secret: 'JBSWY3DPEHPK3PXP', otpauth_url: 'otpauth://x', qr_data_uri: 'data:image/svg+xml,x' });
    return json({}, 404);
  });
  return calls;
}

const helpButton = () => screen.getByRole('button', { name: 'راهنمای این صفحه' });
const dialog = () => screen.findByRole('dialog', { name: 'راهنما' });

beforeEach(() => {
  resetHelpStore();
  window.HTMLElement.prototype.scrollIntoView ??= () => {};
  window.location.hash = HASH;
});
afterEach(() => {
  vi.restoreAllMocks();
  window.location.hash = '';
});

describe('invitation page help', () => {
  it('opens the invitation guide from the intro step', async () => {
    stubServer();
    render(<AcceptInvite base={BASE} />);
    await screen.findByText('new@example.com');
    await userEvent.click(helpButton());
    const panel = await dialog();
    expect(panel.querySelector('.help-bar h2')).toHaveTextContent(GUIDE_TITLE);
    expect(within(panel).getAllByText(/۷۲ ساعت/).length).toBeGreaterThan(0);
  });

  it('is there on the invalid-link screen too, where an invitee needs it most', async () => {
    window.location.hash = '#/accept-invite';
    render(<AcceptInvite base={BASE} />);
    expect(screen.getByText('لینک دعوت معتبر نیست')).toBeInTheDocument();
    await userEvent.click(helpButton());
    expect((await dialog()).querySelector('.help-bar h2')).toHaveTextContent(GUIDE_TITLE);
  });

  it('keeps the token, the QR and what was typed while the invitee reads the help', async () => {
    const calls = stubServer();
    render(<AcceptInvite base={BASE} />);
    await screen.findByText('new@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'شروع راه‌اندازی' }));
    await screen.findByText('JBSWY3DPEHPK3PXP');
    await userEvent.type(screen.getByLabelText(/رمز عبور تازه/), 'Correct-Horse-9');

    await userEvent.click(helpButton());
    const panel = await dialog();
    // nothing in the panel can leave the page …
    expect(panel.querySelector('a[href^="#/help"]')).toBeNull();
    expect(within(panel).queryByRole('button', { name: /رفتن به/ })).toBeNull();
    // … and moving around inside it leaves the address alone
    await userEvent.click(panel.querySelector('.help-link'));
    expect(window.location.hash).toBe(HASH);

    await userEvent.click(within(panel).getByRole('button', { name: 'بستن راهنما' }));
    expect(screen.queryByRole('dialog', { name: 'راهنما' })).toBeNull();
    expect(screen.getByText('JBSWY3DPEHPK3PXP')).toBeInTheDocument();
    expect(screen.getByLabelText(/رمز عبور تازه/)).toHaveValue('Correct-Horse-9');
    // a second enrolment would replace the seed the invitee has already added to the app
    expect(calls.filter((p) => p.endsWith('/enroll'))).toHaveLength(1);
  });

  it('closes the help when the page goes away, so it never covers the next screen', async () => {
    stubServer();
    const { unmount } = render(<AcceptInvite base={BASE} />);
    await screen.findByText('new@example.com');
    await userEvent.click(helpButton());
    await dialog();
    expect(getHelpState().open).toBe(true);
    unmount();
    expect(getHelpState().open).toBe(false);
  });
});
