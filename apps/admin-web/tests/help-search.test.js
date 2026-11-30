import { describe, expect, it } from 'vitest';
import { buildIndex, editDistance, normalizeFa, searchWithFallback } from '../src/help/search.ts';
import { buildRegistry } from '../src/help/registry.ts';
import { MODS, NAV } from './helpFixtures.js';

const index = buildIndex(buildRegistry(MODS, NAV));
const top = (q) => index.search(q)[0]?.entry;

describe('normalizeFa', () => {
  it('folds Arabic letters, ZWNJ, digits, diacritics and punctuation', () => {
    expect(normalizeFa('كيفيت')).toBe('کیفیت');
    expect(normalizeFa('سفارش‌ها')).toBe('سفارش ها');
    expect(normalizeFa('آبی أمیر')).toBe('ابی امیر');
    expect(normalizeFa('۱۲۳ ٤٥٦ 789')).toBe('123 456 789');
    expect(normalizeFa('مُحَمَّد')).toBe('محمد');
    expect(normalizeFa('«ثبت»، **تأیید** (OK)!')).toBe('ثبت تایید ok');
  });
});

describe('help search', () => {
  it('finds a topic by its name, with or without ZWNJ and Arabic letters', () => {
    expect(top('سفارش‌ها')).toMatchObject({ kind: 'topic', slug: 'orders' });
    expect(top('سفارش ها')).toMatchObject({ kind: 'topic', slug: 'orders' });
    expect(top('پردااخت')?.slug).toBe('payments'); // one wrong letter
    expect(top('پرداخت')).toMatchObject({ kind: 'topic', slug: 'payments' });
  });

  it('matches word prefixes and every word of the query', () => {
    expect(top('رسید')?.slug).toBe('payments');
    expect(top('استرداد وجه')).toMatchObject({ kind: 'task', anchor: 'refund' });
    expect(index.search('استرداد خودرو')).toEqual([]);
  });

  it('finds tasks and tabs and points at their anchors', () => {
    const hit = index.search('تأیید رسید')[0].entry;
    expect(hit).toMatchObject({ kind: 'task', slug: 'payments', anchor: 'approve-receipt' });
    expect(hit.crumb).toBe('پرداخت‌ها › رسیدها');
    expect(top('تراکنش')).toMatchObject({ kind: 'tab', anchor: 'transactions' });
  });

  it('searches keywords (English terms, synonyms) and Persian digits', () => {
    expect(top('order')).toMatchObject({ slug: 'orders' });
    expect(top('receipt')?.slug).toBe('payments');
    expect(top('خرید')?.slug).toBe('orders');
  });

  it('finds guides, glossary terms, FAQs and pitfalls', () => {
    expect(top('شروع سریع')).toMatchObject({ kind: 'guide', slug: 'getting-started' });
    const term = index.search('receipt').find((h) => h.entry.kind === 'term');
    expect(term?.entry).toMatchObject({ slug: 'glossary', term: 'رسید' });
    expect(index.search('چرا سفارشم در انتظار').some((h) => h.entry.kind === 'faq')).toBe(true);
    expect(index.search('سفارش تکمیل‌شده را لغو').some((h) => h.entry.kind === 'pitfall')).toBe(true);
  });

  it('resolves links in indexed text to their titles and gives a readable snippet', () => {
    const hit = index.search('دوباره بسازید')[0];
    expect(hit.entry.slug).toBe('orders');
    expect(index.search('رسید')[0].snippet.length).toBeGreaterThan(0);
    const topic = index.entries.find((e) => e.slug === 'orders' && e.kind === 'topic');
    expect(topic.text).toContain('برای پول به پرداخت‌ها نگاه کنید.'); // [[payments]] spelled by its title
    const task = index.entries.find((e) => e.slug === 'orders' && e.kind === 'task');
    expect(task.text).toContain('اگر باز هم ناموفق بود، رسید را بررسی کنید.'); // [[payments#receipts|رسید]] keeps its label
    for (const e of index.entries) expect(e.text, e.title).not.toMatch(/\[\[|\.\.|\*\*/);
  });

  it('returns nothing for an empty or hopeless query', () => {
    expect(index.search('')).toEqual([]);
    expect(index.search('   ')).toEqual([]);
    expect(index.search('zzzzzzzz')).toEqual([]);
  });

  it('limits the number of hits', () => {
    expect(index.search('رسید', 2).length).toBeLessThanOrEqual(2);
  });
});

describe('nearby results (fallback for a longer question)', () => {
  it('keeps the exact search strict and offers the nearest entries separately', () => {
    expect(index.search('استرداد خودرو')).toEqual([]); // strict: every word must match
    const near = index.nearby('استرداد خودرو');
    expect(near.length).toBeGreaterThan(0);
    expect(near.every((h) => h.near === true)).toBe(true);
    expect(near[0].entry).toMatchObject({ kind: 'task', anchor: 'refund' });
  });

  it('ranks entries that match more of the words first', () => {
    const near = index.nearby('تایید رسید خودرو');
    expect(near[0].entry).toMatchObject({ slug: 'payments', anchor: 'approve-receipt' });
  });

  it('does nothing for one word, filler words or words that match nothing', () => {
    expect(index.nearby('رسید')).toEqual([]);
    expect(index.nearby('چطور این')).toEqual([]);
    expect(index.nearby('zzzzzzzz yyyyyyyy')).toEqual([]);
    expect(index.nearby('')).toEqual([]);
  });

  it('ignores words that only occur inside longer words (too weak to suggest anything)', () => {
    expect(index.nearby('ایدار خودرو')).toEqual([]);
  });

  it('searchWithFallback lists exact hits first and adds near hits only when the exact ones are few', () => {
    const near = searchWithFallback(index, 'استرداد خودرو');
    expect(near.length).toBeGreaterThan(0);
    expect(near.every((h) => h.near)).toBe(true);

    const mixed = searchWithFallback(index, 'تایید رسید');
    expect(mixed[0].near).toBeUndefined(); // the exact hit stays first
    const firstNear = mixed.findIndex((h) => h.near);
    if (firstNear >= 0) expect(mixed.slice(firstNear).every((h) => h.near)).toBe(true); // near hits only after the exact ones
    const keys = mixed.map((h) => `${h.entry.kind}|${h.entry.slug}|${h.entry.anchor ?? ''}`);
    expect(new Set(keys).size).toBe(keys.length); // no entry twice

    expect(searchWithFallback(index, 'zzzzzzzz yyyyyyyy')).toEqual([]);
  });

  it('limits the number of near hits', () => {
    expect(index.nearby('استرداد خودرو', 1).length).toBeLessThanOrEqual(1);
  });
});

describe('editDistance', () => {
  it('counts edits and gives up early', () => {
    expect(editDistance('کتاب', 'کتاب')).toBe(0);
    expect(editDistance('کتاب', 'کتب')).toBe(1);
    expect(editDistance('abcdef', 'uvwxyz', 2)).toBe(3);
    expect(editDistance('a', 'abcdef', 2)).toBe(3);
  });
});
