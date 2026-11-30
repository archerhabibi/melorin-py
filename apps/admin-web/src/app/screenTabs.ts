// The `?tab=` values of every screen that has tabs, in the order of the screen's own list (the first one is the default).
// The hubs route on these and tests/help-content.test.js holds the Help Center against them: a new tab cannot ship without
// its help.
export const SCREEN_TABS = {
  payments: ['transactions', 'receipts', 'sms', 'gateways'],
  identity: ['review', 'auto', 'devices'],
  stores: ['stores', 'resellers', 'panels', 'volume', 'prices', 'api', 'notices', 'bots'],
  'reseller-applications': ['applications', 'tasks'],
  'panel-ops': ['ops', 'bulk'],
  settings: ['integrations', 'security', 'login', 'advanced'],
} as const;
