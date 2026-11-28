import { describe, expect, it } from 'vitest';
import { hasMissing, methodRows, safeOpenUrl, storeIdFromSearch } from '../src/miniApp.ts';

describe('account pop-up helpers', () => {
  it('reads only a plain uuid as the store id', () => {
    expect(storeIdFromSearch('?s=0b9c1d2e-3f4a-4b5c-8d6e-7f8091a2b3c4')).toBe('0b9c1d2e-3f4a-4b5c-8d6e-7f8091a2b3c4');
    for (const q of ['', '?s=', '?s=../../x', '?s=<script>', '?x=1']) expect(storeIdFromSearch(q), q).toBeNull();
  });

  it('lists telegram always linked and marks what is missing', () => {
    const rows = methodRows([{ provider: 'google', label: 'a@example.com' }]);
    expect(rows.map((r) => [r.provider, r.linked])).toEqual([
      ['telegram', true],
      ['google', true],
      ['email', false],
    ]);
    expect(hasMissing(rows)).toBe(true);
    expect(hasMissing(methodRows([{ provider: 'google' }, { provider: 'email' }]))).toBe(false);
    expect(
      methodRows(null)
        .filter((r) => r.linked)
        .map((r) => r.provider),
    ).toEqual(['telegram']);
  });

  it('hands only https links to Telegram', () => {
    expect(safeOpenUrl('https://shop.example.com/#/auth/handoff?t=abc&n=google')).toContain('n=google');
    for (const u of ['http://x.example', 'javascript:alert(1)', '//x.example', '', null, 42])
      expect(safeOpenUrl(u), String(u)).toBeNull();
  });
});
