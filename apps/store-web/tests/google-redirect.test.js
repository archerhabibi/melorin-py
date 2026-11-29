import { describe, expect, it } from 'vitest';
import { G_RETURN_MESSAGES, googleReturnMessage, takeGoogleReturn } from '../src/googleRedirect.ts';

describe('coming back from Google (?g=<reason>)', () => {
  it('strips only g and keeps the rest of the query', () => {
    expect(takeGoogleReturn('?g=denied')).toEqual({ reason: 'denied', rest: '' });
    expect(takeGoogleReturn('?utm=x&g=expired&a=1')).toEqual({ reason: 'expired', rest: '?utm=x&a=1' });
    expect(takeGoogleReturn('?utm=x')).toEqual({ reason: null, rest: '?utm=x' });
    expect(takeGoogleReturn('')).toEqual({ reason: null, rest: '' });
  });

  it('never trusts the value: anything that is not a short snake_case token reads as a plain failure', () => {
    for (const bad of ['<script>', 'a b', 'x'.repeat(40), '%E2%80%AE', '../../']) {
      expect(takeGoogleReturn(`?g=${bad}`).reason, bad).toBe('failed');
    }
  });

  it('every reason Core can send has a message, and unknown ones fall back to the failure message', () => {
    // the reasons google_redirect.py redirects with
    for (const r of [
      'unavailable',
      'origin_mismatch',
      'expired',
      'session_expired',
      'denied',
      'failed',
      'unreachable',
      'registration_closed',
      'account_disabled',
      'admin_use_panel',
      'review',
      'merged',
    ]) {
      expect(G_RETURN_MESSAGES[r], r).toBeTruthy();
    }
    expect(googleReturnMessage('who_knows')).toBe(G_RETURN_MESSAGES.failed);
  });

  it('tells the visitor they can keep shopping as a guest whenever Google did not open an account', () => {
    for (const r of ['denied', 'failed', 'expired', 'unavailable', 'review']) {
      expect(G_RETURN_MESSAGES[r], r).toContain('مهمان');
    }
  });
});
