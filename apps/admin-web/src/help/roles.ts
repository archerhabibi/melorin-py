// Who may open and who may change what. Mirrors apps/api/melorin/domain/admin_access.py GRANTS and
// apps/api/melorin/modules/identity/admin_team.py ROLE_LABELS_FA / ROLE_HINTS_FA (the server stays the authority; the help only
// explains). tests/help-roles.test.js pins this table against the one in tests/nav-role-matrix.test.js.
import { AREA_LABEL, SECTION_AREA } from '../app/adminAccess.ts';

export type RoleKey = 'owner' | 'manager' | 'finance' | 'support' | 'viewer';
export type Access = 'rw' | 'r' | '-';

export const ROLE_KEYS: RoleKey[] = ['owner', 'manager', 'finance', 'support', 'viewer'];

export const ROLE_LABEL: Record<RoleKey, string> = {
  owner: 'مالک',
  manager: 'مدیر عملیات',
  finance: 'مالی',
  support: 'پشتیبانی',
  viewer: 'مشاهده‌گر',
};

export const ROLE_HINT: Record<RoleKey, string> = {
  owner: 'دسترسی کامل، از جمله مدیریت ادمین‌ها، تنظیمات و یکپارچه‌سازی‌ها.',
  manager:
    'همه‌ی بخش‌های عملیاتی (سفارش، پرداخت، محصول، زیرساخت، نمایندگان، مشتریان)؛ بدون مدیریت ادمین‌ها و تنظیمات سیستم.',
  finance: 'سفارش‌ها و پرداخت‌ها (ویرایش)، گزارش‌ها و مشاهده‌ی کاتالوگ، نمایندگان و مشتریان.',
  support: 'مشتریان و تیکت‌ها (ویرایش)، مشاهده‌ی سفارش‌ها، پرداخت‌ها و کاتالوگ.',
  viewer: 'فقط مشاهده‌ی بخش‌های عملیاتی؛ هیچ تغییری ممکن نیست.',
};

/** The operational areas (everything except audit / system / admins / self). */
const OPERATIONAL = [
  'overview',
  'reports',
  'orders',
  'payments',
  'catalog',
  'infrastructure',
  'resellers',
  'customers',
  'support',
] as const;
const EVERY_AREA = [...OPERATIONAL, 'audit', 'system', 'admins', 'self'] as const;

const all = (level: Access, areas: readonly string[]) => Object.fromEntries(areas.map((a) => [a, level]));

export const GRANTS: Record<RoleKey, Record<string, Access>> = {
  owner: all('rw', EVERY_AREA),
  manager: { ...all('rw', OPERATIONAL), audit: 'r', self: 'rw' },
  finance: {
    overview: 'r',
    reports: 'r',
    orders: 'rw',
    payments: 'rw',
    catalog: 'r',
    resellers: 'r',
    customers: 'r',
    self: 'rw',
  },
  support: {
    overview: 'r',
    orders: 'r',
    payments: 'r',
    catalog: 'r',
    customers: 'rw',
    support: 'rw',
    self: 'rw',
  },
  viewer: { ...all('r', OPERATIONAL), self: 'rw' },
};

export const accessOf = (role: RoleKey, area: string): Access => GRANTS[role][area] ?? '-';

/** The permission area of a menu section (sections the table does not list are owner-only, like in adminAccess.ts). */
export const areaOfSection = (section: string): string => SECTION_AREA[section] ?? 'system';

export const areaLabel = (area: string): string => (area === 'self' ? 'حساب خود ادمین' : (AREA_LABEL[area] ?? area));

/** Roles that may open an area, and those that may change things in it. */
export function rolesFor(area: string): { view: RoleKey[]; edit: RoleKey[] } {
  return {
    view: ROLE_KEYS.filter((r) => accessOf(r, area) !== '-'),
    edit: ROLE_KEYS.filter((r) => accessOf(r, area) === 'rw'),
  };
}

export const ACCESS_SYMBOL: Record<Access, string> = { rw: 'مشاهده و ویرایش', r: 'فقط مشاهده', '-': 'بدون دسترسی' };
