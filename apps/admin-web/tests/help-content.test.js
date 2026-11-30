// The real Help Center content against the real product: every menu screen and every tab has help, every link resolves, every
// drawer that offers help finds it, and every «label» the help quotes exists in the code, so a renamed button fails here
// instead of misleading an admin.
//
// While writing one file: HELP_ONLY=payments npx vitest run tests/help-content.test.js  (comma-separated content file names)
import { describe, expect, it } from 'vitest';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { flat } from '../src/app/adminNav.ts';
import { SCREEN_TABS } from '../src/app/screenTabs.ts';
import { DETAIL_TABS } from '../src/features/panels/PanelDetailDrawer.tsx';
import { areaOfSection } from '../src/help/roles.ts';
import { buildRegistry, entityTexts } from '../src/help/build.ts';
import { parseInline } from '../src/help/inline.ts';
import { GUIDE_ICONS } from '../src/help/icons.ts';

const only = (process.env.HELP_ONLY ?? '').split(',').filter(Boolean);
const loaders = import.meta.glob('../src/help/content/*.ts');
const wanted = Object.keys(loaders)
  .filter((path) => !only.length || only.includes(path.split('/').pop().replace('.ts', '')))
  .sort();
const registry = buildRegistry(await Promise.all(wanted.map((path) => loaders[path]())));

const REPO = resolve(process.cwd(), '../..');
/** Where a label shown to a person can come from: the web apps, the shared kit, the Core API and the bots. */
const SOURCES = [
  'apps/admin-web/src',
  'apps/store-web/src',
  'packages/web-kit/src',
  'apps/api/melorin',
  'apps/telegram-main',
  'apps/telegram-reseller',
];
const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    if (['node_modules', 'help', '__pycache__', 'tests', 'dist', '.venv'].includes(name)) return [];
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return walk(path);
    return /\.(tsx?|jsx?|py|json)$/.test(name) ? [path] : [];
  });
const squash = (s) => s.replace(/\\u200c|&zwnj;/g, '‌').replace(/\s+/g, ' ');
const files = SOURCES.flatMap((dir) => walk(join(REPO, dir)));
const corpus = squash(files.map((f) => readFileSync(f, 'utf8')).join('\n'));

const labelsOf = (text) => {
  const found = [];
  const visit = (tokens) =>
    tokens.forEach((t) => (t.t === 'ui' ? found.push(t.v) : t.t === 'b' ? visit(t.v) : undefined));
  visit(parseInline(text));
  return found;
};
const entities = [
  ...registry.topics.map((topic) => ({ kind: 'topic', topic })),
  ...registry.guides.map((guide) => ({ kind: 'guide', guide })),
];

describe(`help content${only.length ? ` (${only.join(', ')})` : ''}`, () => {
  it('passes every structural check of the registry', () => {
    // a partial run cannot see the other files: their absence and links into them are not problems of this one
    const absent = (p) => {
      const target = p.match(/(?:link to unknown(?: anchor)?|related|see:?|unknown anchor) «([a-z0-9-]+)/)?.[1];
      return p.startsWith('menu entry') || (target !== undefined && !registry.entity(target));
    };
    expect(only.length ? registry.problems.filter((p) => !absent(p)) : registry.problems).toEqual([]);
  });

  it('quotes only labels that exist in the product', () => {
    const missing = [];
    for (const e of entities)
      for (const text of entityTexts(e))
        for (const label of labelsOf(text))
          if (!corpus.includes(squash(label))) missing.push(`${(e.topic ?? e.guide).slug}: «${label}»`);
    for (const term of registry.glossary)
      for (const label of labelsOf(term.def))
        if (!corpus.includes(squash(label))) missing.push(`glossary ${term.term}: «${label}»`);
    expect([...new Set(missing)]).toEqual([]);
  });

  it('describes exactly the tabs each screen has, starting with the default one', () => {
    for (const [slug, ids] of Object.entries(SCREEN_TABS)) {
      const topic = registry.topic(slug);
      if (!topic && only.length) continue;
      const have = (topic?.tabs ?? []).map((t) => t.id);
      expect([...have].sort(), slug).toEqual([...ids].sort());
      expect(have[0], `${slug}: default tab first`).toBe(ids[0]);
    }
    for (const topic of registry.topics)
      if (!(topic.slug in SCREEN_TABS)) expect(topic.tabs ?? [], `${topic.slug} has no ?tab=`).toEqual([]);
  });

  it('names a real permission area on every tab that overrides it', () => {
    const areas = new Set(flat.map(([section]) => areaOfSection(section)));
    for (const topic of registry.topics)
      for (const tab of topic.tabs ?? []) if (tab.area) expect(areas, `${topic.slug}/${tab.id}`).toContain(tab.area);
  });

  it('uses known guide icons', () => {
    for (const g of registry.guides) expect(Object.keys(GUIDE_ICONS), g.slug).toContain(g.icon);
  });

  it('has help for every drawer: none ships without it, and every target resolves', () => {
    if (only.length) return;
    const missing = [];
    let targets = 0;
    for (const file of walk(join(REPO, 'apps/admin-web/src'))) {
      const code = readFileSync(file, 'utf8');
      for (const opening of code.matchAll(/<Drawer(?=[\s>])/g)) {
        // the help prop is written first, so it is always within the opening tag's first lines
        const head = code.slice(opening.index, opening.index + 200);
        const help = head.match(/^<Drawer\s+help=\{\{ slug: '([^']+)', anchor: (?:'([^']+)'|`ops-\$\{\w+\}`) \}\}/);
        if (!help) {
          missing.push(`${file.slice(REPO.length + 1)}: ${head.split('\n').slice(0, 2).join(' ')}`);
          continue;
        }
        targets += 1;
        const [, slug, anchor] = help;
        // a computed `ops-<tab>` anchor is checked against the panel drawer's tab list below
        if (anchor) expect(registry.anchor(slug, anchor), `${slug}#${anchor}`).toBeTruthy();
      }
    }
    expect(missing).toEqual([]);
    expect(targets).toBeGreaterThan(0);
  });

  it('has help for every tab of the panel drawer', () => {
    if (only.length) return;
    for (const [tab, label] of DETAIL_TABS) {
      expect(registry.anchor('panels', `ops-${tab}`), `panels#ops-${tab}`).toBeTruthy();
      expect(registry.titleOf('panels', `ops-${tab}`), tab).toContain(label);
    }
  });
});
