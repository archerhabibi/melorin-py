// Dialogs and the Help Center. A confirmation is the moment an admin hesitates, so every dialog (confirm, prompt, notice,
// and the shared «delete» flow) carries the help of the action behind it: a «راهنمای این اقدام» button, and F1 / «?» explain
// the same thing. Two parts: the behaviour of the dialog UI, and a lock over the source so a new dialog cannot ship without
// its help and no help target can point at an anchor that does not exist.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { beforeEach, describe, expect, it } from 'vitest';
import HelpPanel from '../src/help/HelpPanel.tsx';
import { resetHelpStore, useHelpState } from '../src/help/helpStore.ts';
import { registry } from '../src/help/registry.ts';
import { useHelpKeys } from '../src/help/useHelpKeys.ts';
import { confirmDialog, DialogHost, noticeDialog, promptDialog } from '../src/shared/ui.tsx';

// The shell of App.tsx in miniature: the key handler, the dialog host and the help panel while it is open.
function Shell() {
  useHelpKeys();
  const state = useHelpState();
  return (
    <>
      <DialogHost />
      {state.open && <HelpPanel />}
    </>
  );
}

const at = (hash) => {
  window.location.hash = hash;
  resetHelpStore();
};
const panel = () => screen.getByRole('dialog', { name: 'راهنما' });
const heading = () => panel().querySelector('.help-bar h2').textContent;
const HELP_BUTTON = 'راهنمای این اقدام';

beforeEach(() => {
  window.HTMLElement.prototype.scrollIntoView ??= () => {};
  window.scrollTo = () => {};
  at('');
});

describe('dialog help', () => {
  it('opens the help of the action from the dialog, and the dialog keeps waiting for its answer', async () => {
    expect(registry.anchor('orders', 'refund-order')).toBeTruthy();
    at('#/orders');
    render(<Shell />);
    let answer;
    act(() => {
      answer = confirmDialog('استرداد انجام شود؟', {
        title: 'استرداد سفارش',
        danger: true,
        help: { slug: 'orders', anchor: 'refund-order' },
      });
    });
    const dialog = await screen.findByRole('dialog', { name: 'استرداد سفارش' });
    await userEvent.click(within(dialog).getByRole('button', { name: HELP_BUTTON }));
    expect(heading()).toContain(registry.titleOf('orders', 'refund-order'));

    // reading the help decides nothing: the question is still open, and cancelling answers «no»
    const still = screen.getByRole('dialog', { name: 'استرداد سفارش' });
    await userEvent.click(within(still).getByRole('button', { name: 'انصراف' }));
    await expect(answer).resolves.toBe(false);
  });

  it('makes F1 explain the open dialog, and the screen again once the dialog is gone', async () => {
    expect(registry.anchor('orders', 'order-drawer')).toBeTruthy();
    at('#/orders');
    render(<Shell />);
    let answer;
    act(() => {
      answer = confirmDialog('ادامه می‌دهید؟', {
        title: 'اتصال اکانت به سفارش',
        help: { slug: 'orders', anchor: 'order-drawer' },
      });
    });
    const dialog = await screen.findByRole('dialog', { name: 'اتصال اکانت به سفارش' });
    await userEvent.keyboard('{F1}');
    expect(heading()).toContain(registry.titleOf('orders', 'order-drawer'));

    await userEvent.click(within(dialog).getByRole('button', { name: 'تأیید' }));
    await expect(answer).resolves.toBe(true);
    expect(heading()).toContain(registry.titleOf('orders'));
    expect(heading()).not.toContain(registry.titleOf('orders', 'order-drawer'));
  });

  it('offers the help button on prompts and notices too, and none on a dialog that declares no help', async () => {
    render(<Shell />);
    act(() => {
      promptDialog('دلیل را بنویسید.', { title: 'ثبت دلیل', help: { slug: 'orders', anchor: 'order-drawer' } });
    });
    let dialog = await screen.findByRole('dialog', { name: 'ثبت دلیل' });
    expect(within(dialog).getByRole('button', { name: HELP_BUTTON })).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'انصراف' }));

    act(() => {
      noticeDialog('این مورد سابقه دارد.', {
        title: 'حذف ممکن نیست',
        help: { slug: 'bundles', anchor: 'delete-bundle' },
      });
    });
    dialog = await screen.findByRole('dialog', { name: 'حذف ممکن نیست' });
    expect(within(dialog).getByRole('button', { name: HELP_BUTTON })).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'متوجه شدم' }));

    act(() => {
      confirmDialog('بدون راهنما', { title: 'بدون راهنما' });
    });
    dialog = await screen.findByRole('dialog', { name: 'بدون راهنما' });
    expect(within(dialog).queryByRole('button', { name: HELP_BUTTON })).toBeNull();
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// The lock over the source.
const SRC = resolve(process.cwd(), 'src');
const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    if (['node_modules', 'help'].includes(name)) return [];
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.tsx?$/.test(name) ? [path] : [];
  });
const files = walk(SRC);
const rel = (file) => file.slice(SRC.length + 1);

/** Everything that opens a dialog: the three promise dialogs, the shared delete flow and the admin-team wrapper. */
const CALL = /\b(confirmDialog|noticeDialog|promptDialog|removeEntity|confirmRun)\(/g;
const ANY_CALL = /\b(?:confirmDialog|noticeDialog|promptDialog|removeEntity|confirmRun)\(/;
/** The unsaved-changes guard of every drawer: the drawer it belongs to declares the help. */
const EXEMPT = ['shared/kitOverlays.tsx'];

const calls = [];
for (const file of files) {
  const code = readFileSync(file, 'utf8');
  for (const match of code.matchAll(CALL)) {
    // a definition (`export async function removeEntity(`), not a use
    if (/function\s+$/.test(code.slice(Math.max(0, match.index - 20), match.index))) continue;
    let segment = code.slice(match.index, match.index + 1500);
    const next = segment.slice(match[0].length).search(ANY_CALL);
    if (next >= 0) segment = segment.slice(0, next + match[0].length);
    const line = code.slice(0, match.index).split('\n').length;
    const flat = segment.replace(/\s+/g, ' ');
    calls.push({ where: `${rel(file)}:${line}`, name: match[1], file: rel(file), flat });
  }
}

/** A wrapper that forwards its options (`message, opts`) or the `help` it was given (`{ …, help }`): its callers carry the literal. */
const forwards = (flat) =>
  /^\w+\(\w+, opts\)/.test(flat) || /\bhelp\s*[,}]/.test(flat.replace(/help:\s*\{[^}]*\}/g, ''));

describe('dialogs have help', () => {
  it('finds the dialogs it is supposed to guard', () => {
    expect(calls.length).toBeGreaterThan(40);
  });

  it('gives every dialog the help of its action', () => {
    const missing = calls
      .filter((c) => !EXEMPT.includes(c.file) && !forwards(c.flat) && !/help:\s*\{\s*slug:\s*'/.test(c.flat))
      .map((c) => `${c.where} ${c.name}: ${c.flat.slice(c.name.length + 1, c.name.length + 70)}`);
    expect(missing).toEqual([]);
  });

  it('points every help target in the code (dialogs, drawers, buttons) at a real topic and anchor', () => {
    const bad = [];
    let targets = 0;
    for (const file of files) {
      const code = readFileSync(file, 'utf8').replace(/\s+/g, ' ');
      for (const m of code.matchAll(/help:\s*\{\s*slug:\s*'([^']+)'\s*,\s*anchor:\s*'([^']+)'\s*\}/g)) {
        targets += 1;
        const [, slug, anchor] = m;
        if (!registry.entity(slug)) bad.push(`${rel(file)}: unknown topic «${slug}»`);
        else if (!registry.anchor(slug, anchor)) bad.push(`${rel(file)}: «${slug}» has no anchor «${anchor}»`);
      }
    }
    expect(bad).toEqual([]);
    expect(targets).toBeGreaterThan(60);
  });
});
