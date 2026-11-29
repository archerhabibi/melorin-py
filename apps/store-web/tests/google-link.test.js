import { describe, expect, it } from 'vitest';
import { classifyConfirm, classifyGoogleLink, confirmGoogleConflict, linkGoogle } from '../src/googleLink.ts';

const err = (code, extra = {}) => ({ error: { code, message: `m:${code}`, ...extra } });

describe('what a Google link answer means', () => {
  it('a plain success, and a success that folded an existing shop account in', () => {
    expect(classifyGoogleLink(200, { ok: true, outcome: 'attached' })).toEqual({ kind: 'linked', merged: false });
    expect(classifyGoogleLink(200, { ok: true, outcome: 'merged' })).toEqual({ kind: 'linked', merged: true });
    expect(classifyGoogleLink(200, null)).toEqual({ kind: 'linked', merged: false });
  });

  it('both conflict codes hand the operation to the customer; only with an operation id', () => {
    for (const code of ['IDENTITY_IN_USE', 'IDENTITY_LINK_REVIEW']) {
      expect(classifyGoogleLink(409, err(code, { details: { operation_id: 'op-1' } }))).toEqual({
        kind: 'confirm',
        operationId: 'op-1',
      });
      expect(classifyGoogleLink(409, err(code)).kind).toBe('error');
    }
  });

  it('an empty account that was folded into the real one means: sign in again with the same Google credential', () => {
    expect(classifyGoogleLink(409, err('IDENTITY_MERGED'))).toEqual({ kind: 'relogin' });
  });

  it('everything else is shown with the server message, or a safe fallback', () => {
    expect(classifyGoogleLink(401, err('GOOGLE_NONCE_INVALID'))).toEqual({
      kind: 'error',
      message: 'm:GOOGLE_NONCE_INVALID',
    });
    expect(classifyGoogleLink(500, null)).toEqual({
      kind: 'error',
      message: 'اتصال Google ناموفق بود؛ دوباره تلاش کنید.',
    });
  });
});

describe('what a confirm answer means', () => {
  it('done, with or without a wallet follow-up', () => {
    expect(classifyConfirm(200, { status: 'confirmed' })).toEqual({ kind: 'done', consolidation: 'none' });
    expect(classifyConfirm(200, { consolidation_required: true })).toEqual({
      kind: 'done',
      consolidation: 'requested',
    });
    expect(classifyConfirm(200, { consolidation_required: true, consolidation: { status: 'running' } })).toEqual({
      kind: 'done',
      consolidation: 'running',
    });
  });

  it('two Telegram accounts need a choice that only the linking tab offers', () => {
    expect(classifyConfirm(409, err('TELEGRAM_CHOICE_REQUIRED'))).toEqual({ kind: 'choose-telegram' });
    expect(classifyConfirm(410, err('OPERATION_EXPIRED'))).toEqual({ kind: 'error', message: 'm:OPERATION_EXPIRED' });
  });
});

describe('the calls', () => {
  const fake = (status, body, seen) => async (path, init) => {
    seen.push([path, JSON.parse(init.body)]);
    return new Response(JSON.stringify(body), { status });
  };

  it('links through the identity endpoint and confirms the operation it was given', async () => {
    const seen = [];
    expect(
      await linkGoogle(fake(409, err('IDENTITY_LINK_REVIEW', { details: { operation_id: 'op-9' } }), seen), 'tok'),
    ).toEqual({ kind: 'confirm', operationId: 'op-9' });
    expect(await confirmGoogleConflict(fake(200, { consolidation_required: true }, seen), 'op-9')).toEqual({
      kind: 'done',
      consolidation: 'requested',
    });
    expect(seen).toEqual([
      ['/api/v1/identity/link/google', { id_token: 'tok' }],
      ['/api/v1/identity/link/confirm', { operation_id: 'op-9' }],
    ]);
  });
});
