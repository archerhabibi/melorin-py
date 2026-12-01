// The help UI end to end in jsdom, on the real content: the shell's entry points (button, F1, «?»), the panel that follows the
// screen / tab / open drawer, its search and way back, and the Help Center page with a deep link and a role that cannot open
// everything.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { groups } from '../src/app/adminNav.ts';
import { HelpButton } from '../src/help/HelpButton.tsx';
import HelpCenter from '../src/help/HelpCenter.tsx';
import HelpPanel from '../src/help/HelpPanel.tsx';
import { openHelp, pushHelpScope, resetHelpStore, useHelpState } from '../src/help/helpStore.ts';
import { helpHref, registry } from '../src/help/registry.ts';
import { useHelpKeys } from '../src/help/useHelpKeys.ts';

// The shell of App.tsx in miniature: the key handler, the button and the panel while it is open.
function Shell({ perms }) {
  useHelpKeys();
  const state = useHelpState();
  return (
    <>
      <HelpButton />
      <input aria-label="فیلد متن" />
      {state.open && <HelpPanel perms={perms} />}
    </>
  );
}

/** Where the admin is: the hash, and the help store that follows it. */
const at = (hash) => {
  window.location.hash = hash;
  resetHelpStore();
};
const panel = () => screen.getByRole('dialog', { name: 'راهنما' });
/** The title in the panel's header bar (the article below it has headings of its own). */
const heading = () => panel().querySelector('.help-bar h2').textContent;

beforeEach(() => {
  window.HTMLElement.prototype.scrollIntoView ??= () => {};
  window.scrollTo = () => {};
  at('');
});

describe('help panel', () => {
  it('opens from the «راهنما» button on the help of the screen and tab the admin is on', async () => {
    at('#/payments?tab=sms');
    render(<Shell />);
    await userEvent.click(screen.getByRole('button', { name: 'راهنما' }));
    expect(heading()).toContain(registry.titleOf('payments', 'sms'));
  });

  it('opens and closes with F1 and «?» / «؟», but never while typing in a field', async () => {
    at('#/orders');
    render(<Shell />);
    await userEvent.keyboard('{F1}');
    expect(panel()).toBeInTheDocument();
    await userEvent.keyboard('{F1}');
    expect(screen.queryByRole('dialog', { name: 'راهنما' })).toBeNull();
    await userEvent.keyboard('?');
    expect(panel()).toBeInTheDocument();
    await userEvent.keyboard('؟');
    expect(screen.queryByRole('dialog', { name: 'راهنما' })).toBeNull();

    const field = screen.getByLabelText('فیلد متن');
    await userEvent.click(field);
    await userEvent.keyboard('?');
    expect(field).toHaveValue('?');
    expect(screen.queryByRole('dialog', { name: 'راهنما' })).toBeNull();
  });

  it('shows the help of the open drawer, and the screen’s again once the drawer is gone', async () => {
    expect(registry.anchor('orders', 'order-drawer')).toBeTruthy();
    at('#/orders');
    render(<Shell />);
    let close;
    act(() => {
      close = pushHelpScope({ slug: 'orders', anchor: 'order-drawer' });
    });
    await userEvent.keyboard('{F1}');
    expect(heading()).toContain(registry.titleOf('orders', 'order-drawer'));
    act(() => close());
    expect(heading()).toContain(registry.titleOf('orders'));
    expect(heading()).not.toContain(registry.titleOf('orders', 'order-drawer'));
  });

  it('keeps a way back after the admin reads elsewhere, and a way to follow the screen again', async () => {
    at('#/orders');
    render(<Shell />);
    await userEvent.keyboard('{F1}');
    expect(within(panel()).queryByRole('button', { name: 'بازگشت' })).toBeNull();
    expect(within(panel()).queryByRole('button', { name: /برگشت به راهنمای آنچه الان باز است/ })).toBeNull();

    act(() => openHelp({ slug: 'payments', anchor: 'receipts' }));
    expect(heading()).toContain(registry.titleOf('payments', 'receipts'));
    await userEvent.click(within(panel()).getByRole('button', { name: /برگشت به راهنمای آنچه الان باز است/ }));
    expect(heading()).toContain(registry.titleOf('orders'));

    act(() => openHelp({ slug: 'payments', anchor: 'receipts' }));
    await userEvent.click(within(panel()).getByRole('button', { name: 'بازگشت' }));
    expect(heading()).toContain(registry.titleOf('orders'));
  });

  it('suggests the nearest articles, marked as partial matches, when a question has words the help does not use', async () => {
    at('#/orders');
    render(<Shell />);
    await userEvent.keyboard('{F1}');
    const box = within(panel()).getByRole('combobox', { name: 'جستجو در راهنما' });
    await userEvent.type(box, 'کوپن چندبار');
    const hits = await within(panel()).findAllByRole('option');
    expect(hits.length).toBeGreaterThan(0);
    expect(within(panel()).getByRole('status')).toHaveTextContent('نزدیک');
    expect(hits[0]).toHaveTextContent('مطابقت جزئی');
    expect(hits[0]).toHaveTextContent('کوپن‌ها');
  });

  it('searches in Persian, opens the pick, and clears the search before it closes', async () => {
    at('#/orders');
    render(<Shell />);
    await userEvent.keyboard('{F1}');
    const box = within(panel()).getByRole('combobox', { name: 'جستجو در راهنما' });
    await userEvent.type(box, 'رسید');
    const hits = await within(panel()).findAllByRole('option');
    expect(hits.length).toBeGreaterThan(0);

    // the first Escape only clears the search; the panel stays
    await userEvent.keyboard('{Escape}');
    expect(box).toHaveValue('');
    expect(panel()).toBeInTheDocument();

    await userEvent.type(box, 'رسید');
    await userEvent.click((await within(panel()).findAllByRole('option'))[0]);
    expect(box).toHaveValue('');
    expect(within(panel()).queryByRole('listbox')).toBeNull();

    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'راهنما' })).toBeNull();
  });

  it('says so, instead of failing, for a screen that has no help', async () => {
    at('#/orders');
    render(<Shell />);
    act(() => openHelp({ slug: 'no-such-screen' }));
    expect(within(panel()).getByText('برای این صفحه هنوز راهنمایی نوشته نشده است.')).toBeInTheDocument();
  });
});

describe('help center page', () => {
  const cards = () => [...document.querySelectorAll('a.help-card')];

  it('lists the start guides, the glossary and the help of every menu screen', () => {
    at('#/help');
    render(<HelpCenter />);
    expect(screen.getByRole('heading', { name: 'چطور می‌توانیم کمک کنیم؟' })).toBeInTheDocument();
    const hrefs = cards().map((a) => a.getAttribute('href'));
    for (const g of registry.guides) expect(hrefs, g.slug).toContain(helpHref(g.slug));
    expect(hrefs).toContain(helpHref('glossary'));
    for (const [, items] of groups) for (const [, , slug] of items) expect(hrefs, slug).toContain(helpHref(slug));
  });

  it('lists every task of every screen under «می‌خواهم…»', () => {
    at('#/help');
    render(<HelpCenter />);
    const howto = document.querySelector('.help-howto');
    const links = [...howto.querySelectorAll('a')].map((a) => a.getAttribute('href'));
    for (const topic of registry.topics) {
      expect(links, topic.slug).toContain(helpHref(topic.slug, topic.tasks[0].id));
    }
  });

  it('searches, and a pick opens that article', async () => {
    at('#/help');
    render(<HelpCenter />);
    await userEvent.type(screen.getByRole('combobox', { name: 'جستجو در راهنما' }), 'درگاه پرداخت');
    const hits = await screen.findAllByRole('option');
    expect(hits.length).toBeGreaterThan(0);
    // while searching, the page shows results only
    expect(document.querySelector('.help-howto')).toBeNull();
    await userEvent.click(hits[0]);
    expect(window.location.hash).toMatch(/^#\/help\?topic=/);
  });

  it('opens a deep link on its own tab, with a path, a table of contents and the neighbours', () => {
    const payments = registry.topic('payments');
    const receipts = payments.tabs.find((t) => t.id === 'receipts');
    at('#/help?topic=payments&anchor=receipts');
    render(<HelpCenter />);
    expect(within(screen.getByRole('navigation', { name: 'مسیر' })).getByText(payments.section)).toHaveAttribute(
      'aria-current',
      'page',
    );
    const toc = screen.getByRole('navigation', { name: 'در این راهنما' });
    expect(within(toc).getByRole('link', { name: receipts.title })).toHaveAttribute('aria-current', 'true');
    const index = registry.topics.indexOf(payments);
    const neighbours = [registry.topics[index - 1], registry.topics[index + 1]].filter(Boolean);
    for (const n of neighbours) expect(screen.getByRole('link', { name: n.section })).toBeInTheDocument();
  });

  it('marks the screens a limited role cannot open', () => {
    at('#/help');
    const { unmount } = render(<HelpCenter role="owner" />);
    expect(document.querySelectorAll('a.help-card[data-locked]')).toHaveLength(0);
    unmount();
    render(<HelpCenter role="support" />);
    const locked = [...document.querySelectorAll('a.help-card[data-locked]')].map((a) => a.getAttribute('href'));
    expect(locked).toContain(helpHref('settings'));
    expect(locked).toContain(helpHref('admin-team'));
    expect(locked).not.toContain(helpHref('tickets'));
  });
});
