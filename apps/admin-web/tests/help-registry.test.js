import { describe, expect, it } from 'vitest';
import { buildRegistry, helpHref } from '../src/help/registry.ts';
import { MODS, NAV, guide, orders, payments } from './helpFixtures.js';

const build = (mods = MODS) => buildRegistry(mods, NAV);
const clone = (x) => structuredClone(x);

describe('help registry', () => {
  it('orders topics like the menu and indexes topics, guides and anchors', () => {
    const r = build([{ topics: [payments, orders], guides: [guide] }]);
    expect(r.topics.map((t) => t.slug)).toEqual(['orders', 'payments']);
    expect(r.topic('payments')?.section).toBe('پرداخت‌ها');
    expect(r.guide('getting-started')?.title).toBe('شروع سریع');
    expect(r.entity('orders')?.kind).toBe('topic');
    expect(r.entity('getting-started')?.kind).toBe('guide');
    expect(r.entity('nope')).toBeUndefined();
    expect(r.groupOf('orders')).toBe('فروش');
    expect(r.iconOf('orders')).toBeTruthy();
    expect(r.iconOf('getting-started')).toBeUndefined();
  });

  it('knows the anchors of a topic: sections, tabs, parts and tasks (also those of a tab)', () => {
    const ids = build()
      .anchors('payments')
      .map((a) => a.id);
    expect(ids).toEqual(['intro', 'transactions', 'receipts', 'approve-receipt', 'common-tasks', 'refund']);
    expect(build().anchor('payments', 'receipts')?.kind).toBe('tab');
    expect(build().anchor('payments', 'approve-receipt')).toMatchObject({ kind: 'task', parent: 'receipts' });
    expect(build().anchor('orders', 'faq')?.kind).toBe('section');
    expect(build().anchor('payments', 'faq')).toBeUndefined(); // no faq, no anchor
  });

  it('lets a tab be called `tasks` without clashing with the «common tasks» section', () => {
    const part = (id, title) => ({ id, title, summary: title, blocks: [{ kind: 'p', text: title }] });
    const withTabs = { ...orders, tabs: [part('applications', 'درخواست‌ها'), part('tasks', 'اقدامات تکمیلی')] };
    const r = build([{ topics: [withTabs, payments] }]);
    expect(r.problems).toEqual([]);
    expect(r.anchor('orders', 'tasks')?.kind).toBe('tab');
    expect(r.anchor('orders', 'common-tasks')?.kind).toBe('section');
    expect(r.titleOf('orders', 'tasks')).toContain('اقدامات تکمیلی');
  });

  it('spells link targets', () => {
    const r = build();
    expect(r.titleOf('payments')).toBe('پرداخت‌ها');
    expect(r.titleOf('payments', 'receipts')).toBe('پرداخت‌ها › رسیدها');
    expect(r.titleOf('payments', 'unknown')).toBe('پرداخت‌ها');
    expect(r.titleOf('nope')).toBeUndefined();
  });

  it('accepts consistent content without problems', () => {
    expect(build().problems).toEqual([]);
  });

  it('builds deep links', () => {
    expect(helpHref()).toBe('#/help');
    expect(helpHref('payments')).toBe('#/help?topic=payments');
    expect(helpHref('payments', 'receipts')).toBe('#/help?topic=payments&anchor=receipts');
  });

  describe('reports', () => {
    const problems = (mods) => build(mods).problems.join('\n');

    it('a menu entry without help, and a topic without a menu entry', () => {
      expect(problems([{ topics: [orders] }])).toContain('(payments) has no help topic');
      expect(problems([{ topics: [orders, payments, { ...orders, slug: 'ghost' }] }])).toContain(
        'topic «ghost» matches no menu entry',
      );
    });

    it('a section that is not the menu label', () => {
      const p = clone(payments);
      p.section = 'پرداخت';
      expect(problems([{ topics: [orders, p] }])).toContain('is not the menu label');
    });

    it('duplicates and slug collisions', () => {
      expect(problems([{ topics: [orders, payments, orders] }])).toContain('«orders» is defined twice');
      expect(problems([{ topics: [orders, payments], guides: [{ ...guide, slug: 'orders' }] }])).toContain(
        'collides with a menu slug',
      );
    });

    it('broken links: unknown topic and unknown anchor', () => {
      const o = clone(orders);
      o.intro = [{ kind: 'p', text: 'به [[nowhere]] و [[payments#missing]] بروید.' }];
      const text = problems([{ topics: [o, payments] }]);
      expect(text).toContain('link to unknown «nowhere»');
      expect(text).toContain('unknown anchor «payments#missing»');
    });

    it('a repeated or non-kebab anchor id', () => {
      const p = clone(payments);
      p.tasks.push({ id: 'receipts', title: 'x', steps: ['y'] });
      p.tabs[0].id = 'Bad_Id';
      const text = problems([{ topics: [orders, p] }]);
      expect(text).toContain('anchor «receipts» is used twice');
      expect(text).toContain('part id «Bad_Id» is not kebab-case');
    });

    it('empty blocks, a ragged table, a one-stage flow and blank text', () => {
      const o = clone(orders);
      o.intro = [
        { kind: 'list', items: [] },
        { kind: 'table', head: ['الف', 'ب'], rows: [['۱']] },
        { kind: 'flow', items: ['تنها'] },
        { kind: 'p', text: '   ' },
      ];
      const text = problems([{ topics: [o, payments] }]);
      expect(text).toContain('an empty «list» block');
      expect(text).toContain('table row 1 has 1 cells, head has 2');
      expect(text).toContain('a flow needs at least two stages');
      expect(text).toContain('a blank text in a «p» block');
    });

    it('missing tasks, steps and summary', () => {
      const o = clone(orders);
      o.tasks = [];
      const p = clone(payments);
      p.summary = '';
      p.tasks[0].steps = [];
      const text = problems([{ topics: [o, p] }]);
      expect(text).toContain('topic orders: no tasks');
      expect(text).toContain('topic payments: no summary');
      expect(text).toContain('task «refund» has no steps');
    });

    it('related slugs and glossary references must exist', () => {
      const p = clone(payments);
      p.related = ['orders', 'void'];
      const text = problems([{ topics: [orders, p], glossary: [{ term: 'الف', def: 'ب', see: ['ghost'] }] }]);
      expect(text).toContain('related «void» does not exist');
      expect(text).toContain('see «ghost» does not exist');
    });
  });
});
