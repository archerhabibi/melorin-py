import { describe, expect, it } from 'vitest';
import { parseHandoffHash } from '../src/linkingTab.ts';

describe('bot handoff hash', () => {
  it('reads the single-use token and defaults to the dashboard', () => {
    expect(parseHandoffHash('#/auth/handoff?t=abc_DEF-123')).toEqual({ token: 'abc_DEF-123', toLinking: false });
  });

  it('opens the linking tab only for the one known destination', () => {
    expect(parseHandoffHash('#/auth/handoff?t=abc&n=linking')).toEqual({ token: 'abc', toLinking: true });
  });

  it('never follows any other destination, path or extra parameter', () => {
    for (const hash of [
      '#/auth/handoff?t=abc&n=admin',
      '#/auth/handoff?t=abc&n=linking&x=1',
      '#/auth/handoff?t=abc&n=',
      '#/auth/handoff?n=linking&t=abc',
      '#/auth/handoff?t=a/b',
      '#/dashboard',
      '',
    ]) {
      expect(parseHandoffHash(hash), hash).toBeNull();
    }
  });
});
