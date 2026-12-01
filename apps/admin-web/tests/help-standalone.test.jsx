// The help panel opened before sign-in (sign-in and invitation pages): it may show every guide, but nothing in it may take the
// visitor off the page. The invitation token is in the URL hash and the half-finished set-up (QR, password) in the page's
// memory, so a link to #/help or a «go to the screen» button there would destroy both.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import HelpPanel from '../src/help/HelpPanel.tsx';
import { openHelp, resetHelpStore } from '../src/help/helpStore.ts';

const INVITE_HASH = '#/accept-invite?t=one-time-token';
const panel = () => screen.getByRole('dialog', { name: 'راهنما' });

beforeEach(() => {
  window.HTMLElement.prototype.scrollIntoView ??= () => {};
  window.scrollTo = () => {};
  window.location.hash = INVITE_HASH;
  resetHelpStore();
});

describe('help panel, standalone', () => {
  it('has no way out of the page: no Help Center links, no «go to the screen» button, no F1 hint', () => {
    openHelp({ slug: 'payments' });
    render(<HelpPanel standalone />);
    const el = panel();
    expect(el.querySelector('a[href^="#/help"]')).toBeNull();
    expect(within(el).queryByRole('link')).toBeNull();
    expect(within(el).queryByRole('button', { name: /رفتن به/ })).toBeNull();
    expect(el.querySelector('footer')).toBeNull();
    expect(el.textContent).not.toContain('F1');
  });

  it('does not offer to «go back to the help of what is open»: before sign-in nothing is open', () => {
    // the panel's context would be the dashboard (the hash names no screen), which is not on the invitee's screen at all
    openHelp({ slug: 'accept-invite' });
    render(<HelpPanel standalone />);
    expect(panel().querySelector('.help-follow')).toBeNull();
  });

  it('still reads like the full help: header, search, tabs of the topic', async () => {
    openHelp({ slug: 'payments' });
    render(<HelpPanel standalone />);
    expect(panel().querySelector('.help-bar h2')).toHaveTextContent('پرداخت');
    expect(within(panel()).getByRole('combobox', { name: 'جستجو در راهنما' })).toBeInTheDocument();
    await userEvent.click(within(panel().querySelector('.help-tabs')).getAllByRole('button')[1]);
    expect(window.location.hash).toBe(INVITE_HASH);
  });

  it('keeps the URL (and so the invitation token) while the visitor moves around the help', async () => {
    openHelp({ slug: 'login-and-recovery' });
    render(<HelpPanel standalone />);
    // an in-help link (a [[topic]] reference) is a button that changes what the panel shows, never the address
    const links = panel().querySelectorAll('.help-link');
    expect(links.length).toBeGreaterThan(0);
    await userEvent.click(links[0]);
    expect(window.location.hash).toBe(INVITE_HASH);
  });

  it('is unchanged for the signed-in shell: it still offers the Help Center and the screen', () => {
    openHelp({ slug: 'payments' });
    render(<HelpPanel />);
    const el = panel();
    expect(el.querySelector('a[href^="#/help"]')).not.toBeNull();
    expect(within(el).getByRole('button', { name: /رفتن به/ })).toBeInTheDocument();
    expect(el.querySelector('footer')).not.toBeNull();
  });

  it('still offers the way back to the screen the admin is on when the help is opened elsewhere (signed in)', async () => {
    window.location.hash = '#/orders';
    resetHelpStore();
    openHelp({ slug: 'payments' });
    render(<HelpPanel />);
    expect(panel().querySelector('.help-follow')).not.toBeNull();
  });
});
