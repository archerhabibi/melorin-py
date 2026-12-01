import { describe, expect, it } from 'vitest';
import { linksIn, parseInline, parseLink, plainText } from '../src/help/inline.ts';

describe('help inline markup', () => {
  it('parses bold, code, UI labels and links in one sentence', () => {
    expect(parseInline('روی «افزودن پنل» بزنید و `https://x.y` را **با دقت** وارد کنید؛ [[panels]]')).toEqual([
      { t: 'text', v: 'روی ' },
      { t: 'ui', v: 'افزودن پنل' },
      { t: 'text', v: ' بزنید و ' },
      { t: 'code', v: 'https://x.y' },
      { t: 'text', v: ' را ' },
      { t: 'b', v: [{ t: 'text', v: 'با دقت' }] },
      { t: 'text', v: ' وارد کنید؛ ' },
      { t: 'link', slug: 'panels', anchor: undefined, label: undefined },
    ]);
  });

  it('keeps plain text and unmatched markers as text', () => {
    expect(parseInline('بدون نشانه')).toEqual([{ t: 'text', v: 'بدون نشانه' }]);
    expect(parseInline('یک ** تنها و « باز')).toEqual([{ t: 'text', v: 'یک ** تنها و « باز' }]);
    expect(parseInline('')).toEqual([]);
  });

  it('lets bold wrap the other forms', () => {
    expect(parseInline('**«ثبت» را بزنید**')).toEqual([
      {
        t: 'b',
        v: [
          { t: 'ui', v: 'ثبت' },
          { t: 'text', v: ' را بزنید' },
        ],
      },
    ]);
  });

  it('parses the four link forms', () => {
    expect(parseLink('payments')).toEqual({ t: 'link', slug: 'payments', anchor: undefined, label: undefined });
    expect(parseLink('payments#receipts')).toEqual({
      t: 'link',
      slug: 'payments',
      anchor: 'receipts',
      label: undefined,
    });
    expect(parseLink('payments|پرداخت‌ها')).toEqual({
      t: 'link',
      slug: 'payments',
      anchor: undefined,
      label: 'پرداخت‌ها',
    });
    expect(parseLink(' payments#receipts | تب رسیدها ')).toEqual({
      t: 'link',
      slug: 'payments',
      anchor: 'receipts',
      label: 'تب رسیدها',
    });
  });

  it('lists the links of a text, also inside bold', () => {
    expect(linksIn('به [[orders]] و **[[payments#sms|پیامک]]** نگاه کنید')).toEqual([
      { slug: 'orders', anchor: undefined },
      { slug: 'payments', anchor: 'sms' },
    ]);
    expect(linksIn('هیچ پیوندی نیست')).toEqual([]);
  });

  it('spells a text without markup, naming a bare link by its target title', () => {
    const resolve = (slug, anchor) => (slug === 'payments' ? `پرداخت‌ها${anchor ? ' › رسیدها' : ''}` : undefined);
    expect(
      plainText('**مهم:** `ABC` را در «تب» ببینید — [[payments#receipts]] / [[orders|سفارش‌ها]] / [[x]]', resolve),
    ).toBe('مهم: ABC را در تب ببینید — پرداخت‌ها › رسیدها / سفارش‌ها / x');
  });
});
