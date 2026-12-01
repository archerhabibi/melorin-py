import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { SECTION_AREA, sectionAllowed } from '../src/app/adminAccess.ts';
import {
  ACCESS_SYMBOL,
  GRANTS,
  ROLE_HINT,
  ROLE_KEYS,
  ROLE_LABEL,
  accessOf,
  areaOfSection,
  rolesFor,
} from '../src/help/roles.ts';

const toPerms = (role) => Object.entries(GRANTS[role]).map(([area, mode]) => `${area}:${mode}`);

describe('help role matrix', () => {
  it('uses the labels and hints the server sends (admin_team.py)', () => {
    const py = readFileSync('../api/melorin/modules/identity/admin_team.py', 'utf8');
    const grab = (name) => {
      const block = py.match(new RegExp(`${name}[^=]*= \\{([\\s\\S]*?)\\n\\}`))?.[1] ?? '';
      return Object.fromEntries(
        [...block.matchAll(/admin_access\.(\w+): "([^"]+)"/g)].map((m) => [m[1].toLowerCase(), m[2]]),
      );
    };
    expect(grab('ROLE_LABELS_FA')).toEqual(ROLE_LABEL);
    expect(grab('ROLE_HINTS_FA')).toEqual(ROLE_HINT);
  });

  it('lists exactly the roles of the server', () => {
    const py = readFileSync('../api/melorin/domain/admin_access.py', 'utf8');
    expect(py).toContain('ROLES: tuple[str, ...] = (OWNER, MANAGER, FINANCE, SUPPORT, VIEWER)');
    expect(ROLE_KEYS).toEqual(['owner', 'manager', 'finance', 'support', 'viewer']);
  });

  it('matches what each role is told it can do', () => {
    // owner: everything; manager: every operational area + audit (read); finance: orders + payments (write);
    // support: customers + support (write); viewer: operational areas read-only (ROLE_HINTS_FA).
    for (const area of ['system', 'admins', 'audit', 'orders', 'self']) expect(accessOf('owner', area)).toBe('rw');
    expect(accessOf('manager', 'infrastructure')).toBe('rw');
    expect(accessOf('manager', 'audit')).toBe('r');
    expect(accessOf('manager', 'system')).toBe('-');
    expect(accessOf('manager', 'admins')).toBe('-');
    expect(['orders', 'payments'].map((a) => accessOf('finance', a))).toEqual(['rw', 'rw']);
    expect(['catalog', 'resellers', 'customers', 'reports'].map((a) => accessOf('finance', a))).toEqual([
      'r',
      'r',
      'r',
      'r',
    ]);
    expect(accessOf('finance', 'infrastructure')).toBe('-');
    expect(['customers', 'support'].map((a) => accessOf('support', a))).toEqual(['rw', 'rw']);
    expect(['orders', 'payments', 'catalog'].map((a) => accessOf('support', a))).toEqual(['r', 'r', 'r']);
    expect(accessOf('support', 'reports')).toBe('-');
    expect(accessOf('viewer', 'orders')).toBe('r');
    expect(accessOf('viewer', 'support')).toBe('r');
    expect(accessOf('viewer', 'audit')).toBe('-');
    for (const role of ROLE_KEYS) expect(accessOf(role, 'self')).toBe('rw'); // every admin manages their own account
  });

  it('agrees with the menu: a role sees a section exactly when the table gives it the section area', () => {
    for (const role of ROLE_KEYS)
      for (const section of Object.keys(SECTION_AREA))
        expect(sectionAllowed(toPerms(role), section), `${role} / ${section}`).toBe(
          accessOf(role, SECTION_AREA[section]) !== '-',
        );
  });

  it('lists who can view and who can edit an area', () => {
    expect(rolesFor('payments')).toEqual({
      view: ['owner', 'manager', 'finance', 'support', 'viewer'],
      edit: ['owner', 'manager', 'finance'],
    });
    expect(rolesFor('admins')).toEqual({ view: ['owner'], edit: ['owner'] });
    expect(rolesFor('audit')).toEqual({ view: ['owner', 'manager'], edit: ['owner'] });
  });

  it('treats sections the menu table does not list as owner-only (system)', () => {
    expect(areaOfSection('داشبورد')).toBe('overview');
    expect(areaOfSection('چیزی که نیست')).toBe('system');
  });

  it('has a label for every access level', () => {
    expect(Object.keys(ACCESS_SYMBOL).sort()).toEqual(['-', 'r', 'rw']);
  });
});
