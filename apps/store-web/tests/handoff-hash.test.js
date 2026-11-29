import { describe, expect, it } from 'vitest';
import { parseHandoffHash } from '../src/linkingTab.ts';

describe('bot handoff hash (fallback while Google redirect login is not configured)', () => {
  it('reads the single-use token; there is only one destination', () => {
    expect(parseHandoffHash('#/auth/handoff?t=abc_DEF-123')).toEqual({ token: 'abc_DEF-123' });
  });

  it('never follows a destination, path or extra parameter', () => {
    for (const hash of [
      '#/auth/handoff?t=abc&n=linking',
      '#/auth/handoff?t=abc&n=google',
      '#/auth/handoff?t=abc&n=admin',
      '#/auth/handoff?t=abc&x=1',
      '#/auth/handoff?n=linking&t=abc',
      '#/auth/handoff?t=a/b',
      '#/dashboard',
      '',
    ]) {
      expect(parseHandoffHash(hash), hash).toBeNull();
    }
  });
});
