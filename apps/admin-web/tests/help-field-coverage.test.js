// Field coverage lock: every form control a screen shows (Field, Toggle, Segmented) is explained somewhere in the Help Center.
// tests/help-content.test.js proves that every quoted «label» exists in the product; this is the other direction: a setting
// added to a form cannot ship without a word of help. The match is on the label the admin reads (the part in parentheses is
// an example, not the name), after the same normalisation the search uses for Persian.
//
// PENDING is a ratchet like tests/typing-ratchet.test.js: it may only shrink. Document the control, then delete its entry.
import { describe, expect, it } from 'vitest';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { buildRegistry, entityTexts } from '../src/help/build.ts';

const loaders = import.meta.glob('../src/help/content/*.ts');
const registry = buildRegistry(
  await Promise.all(
    Object.keys(loaders)
      .sort()
      .map((path) => loaders[path]()),
  ),
);

const squash = (s) =>
  s
    .replace(/\u200c/g, '')
    .replace(/[\u064a\u0649]/g, '\u06cc')
    .replace(/\u0643/g, '\u06a9')
    .replace(/\s+/g, ' ')
    .trim();
const helpText = squash(
  [
    ...registry.topics.map((topic) => ({ kind: 'topic', topic })),
    ...registry.guides.map((guide) => ({ kind: 'guide', guide })),
  ]
    .flatMap((entity) => entityTexts(entity))
    .join(' \n ') +
    ' ' +
    registry.glossary.map((g) => `${g.term} ${g.en ?? ''} ${g.def}`).join(' '),
);

/** Known gaps (file → labels). Shrink only. */
const PENDING = {};

const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : /\.tsx$/.test(name) ? [path] : [];
  });

/** The Persian, literal `label` of every Field / Toggle / Segmented in the feature screens. */
function controlLabels() {
  const base = join(process.cwd(), 'src/features');
  const found = [];
  for (const file of walk(base).sort()) {
    const code = readFileSync(file, 'utf8');
    for (const open of code.matchAll(/<(Field|Toggle|Segmented)(?=[\s>])/g)) {
      // the opening tag ends at the first `>` that is not the arrow of a handler
      const chunk = code.slice(open.index, open.index + 700);
      const end = chunk.search(/(?<!=)>/);
      const tag = end > 0 ? chunk.slice(0, end) : chunk;
      const m = tag.match(/(?<![-\w])label=(?:"([^"]+)"|'([^']+)'|\{`([^`$]+)`\}|\{'([^']+)'\})/);
      const label = m && (m[1] ?? m[2] ?? m[3] ?? m[4]);
      if (!label || !/[؀-ۿ]/.test(label)) continue;
      // «بخش …» names a hub's own tab switch for screen readers: its help is the hub's tabs, not a setting
      if (open[1] === 'Segmented' && label.startsWith('بخش ')) continue;
      found.push({ file: file.slice(base.length + 1), label, name: squash(label.replace(/\([^)]*\)/g, '')) });
    }
  }
  return found;
}

const controls = controlLabels();

describe('help field coverage', () => {
  it('finds the form controls of the screens', () => {
    expect(controls.length).toBeGreaterThan(100);
  });

  it('explains every form control, except the known gaps', () => {
    const missing = controls
      .filter((c) => !helpText.includes(c.name))
      .filter((c) => !(PENDING[c.file] ?? []).includes(c.label))
      .map((c) => `${c.file}: «${c.label}»`);
    expect([...new Set(missing)]).toEqual([]);
  });

  it('keeps the known gaps honest: a documented control leaves PENDING', () => {
    const stale = Object.entries(PENDING).flatMap(([file, labels]) =>
      labels
        .filter((label) => {
          const hits = controls.filter((c) => c.file === file && c.label === label);
          return hits.length === 0 || hits.every((c) => helpText.includes(c.name));
        })
        .map((label) => `${file}: «${label}»`),
    );
    expect(stale).toEqual([]);
  });
});
