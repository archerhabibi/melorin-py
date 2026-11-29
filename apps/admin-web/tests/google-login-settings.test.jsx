import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import GoogleLoginSettings from '../src/features/settings/GoogleLoginSettings.tsx';

const ID = '123456789012-abc123def456.apps.googleusercontent.com';
const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
const google = (over = {}) => ({
  enabled: true,
  client_id: ID,
  admin_login: true,
  store_login: true,
  redirect_login: true,
  client_secret_set: false,
  source: 'panel',
  suggested_origins: [],
  redirect_uris: [
    'https://shop.example.com/api/v1/auth/google/callback',
    'https://reseller.example.org/api/v1/auth/google/callback',
  ],
  ...over,
});

let puts;
function mount(cfg) {
  puts = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const req = input instanceof Request ? input : null;
    const url = String(req ? req.url : input);
    const method = (req ? req.method : init?.method) || 'GET';
    const path = url.replace(/^https?:\/\/[^/]+/, '');
    if (method === 'PUT' && path === '/api/v1/admin/integrations/google') {
      puts.push(JSON.parse(req ? await req.clone().text() : init.body));
      return json(google());
    }
    if (path.startsWith('/api/v1/admin/integrations')) return json({ google: cfg });
    return json({});
  });
  const toast = vi.fn();
  render(<GoogleLoginSettings api={{ base: 'http://core.test' }} toast={toast} />);
  return toast;
}
afterEach(() => vi.restoreAllMocks());

describe('Google login settings: the bot account button needs the redirect flow', () => {
  it('lists every Redirect URI to paste into Google Cloud Console (main store and reseller domains)', async () => {
    mount(google());
    expect(await screen.findByText('https://shop.example.com/api/v1/auth/google/callback')).toBeInTheDocument();
    expect(screen.getByText('https://reseller.example.org/api/v1/auth/google/callback')).toBeInTheDocument();
  });

  it('says plainly that the account page is off until a Client Secret is saved', async () => {
    mount(google({ client_secret_set: false }));
    expect(await screen.findByTestId('google-redirect-status')).toHaveTextContent('غیرفعال است');
  });

  it('a stored secret is never shown, and the page reports the account page as active', async () => {
    mount(google({ client_secret_set: true }));
    const status = await screen.findByTestId('google-redirect-status');
    expect(status).toHaveTextContent('فعال است');
    expect(screen.getByPlaceholderText(/ذخیره‌شده/)).toHaveValue('');
  });

  it('saving a new secret sends it once; saving again without touching it keeps the stored one (null)', async () => {
    mount(google({ client_secret_set: true }));
    await userEvent.click(await screen.findByRole('button', { name: 'ذخیره' }));
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toMatchObject({ client_id: ID, redirect_login: true, client_secret: null });

    await userEvent.type(screen.getByPlaceholderText(/ذخیره‌شده/), 'GOCSPX-new-secret');
    await userEvent.click(screen.getByRole('button', { name: 'ذخیره' }));
    await waitFor(() => expect(puts).toHaveLength(2));
    expect(puts[1].client_secret).toBe('GOCSPX-new-secret');
  });

  it('the clear checkbox sends an empty string, which Core reads as "remove the secret"', async () => {
    mount(google({ client_secret_set: true }));
    await userEvent.click(await screen.findByLabelText('حذف Secret ذخیره‌شده'));
    await userEvent.click(screen.getByRole('button', { name: 'ذخیره' }));
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0].client_secret).toBe('');
  });
});
