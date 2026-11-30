// The Help Center registry: every `content/*.ts` module is collected here (so adding a content file needs no edit in this one),
// ordered like the admin menu, indexed by slug / anchor, and checked. `buildRegistry` is pure so the tests can feed it fixtures;
// `registry` is the real one the UI uses. `registry.problems` lists everything the content tests refuse (see tests/help-*.test.js).
import type { LucideIcon } from 'lucide-react';
import { flat as navFlat, groups as navGroups } from '../app/adminNav.ts';
import { linksIn } from './inline.ts';
import type { GlossaryTerm, HelpBlock, HelpGuide, HelpPart, HelpTask, HelpTopic } from './types.ts';

export interface ContentModule {
  topics?: HelpTopic[];
  guides?: HelpGuide[];
  glossary?: GlossaryTerm[];
}

export type Entity = { kind: 'topic'; topic: HelpTopic } | { kind: 'guide'; guide: HelpGuide };
export type AnchorKind = 'section' | 'tab' | 'part' | 'task';
export interface AnchorInfo {
  id: string;
  kind: AnchorKind;
  title: string;
  part?: HelpPart;
  task?: HelpTask;
  /** the tab / part a task belongs to */
  parent?: string;
  parentKind?: 'tab' | 'part';
}

/** Section anchors every topic can be linked by. */
export const SECTION_ANCHORS = ['intro', 'tasks', 'faq', 'pitfalls'] as const;
const KEBAB = /^[a-z0-9]+(-[a-z0-9]+)*$/;

export const SECTION_TITLE: Record<(typeof SECTION_ANCHORS)[number], string> = {
  intro: 'معرفی',
  tasks: 'کارهای رایج',
  faq: 'پرسش‌های پرتکرار',
  pitfalls: 'اشتباهات رایج',
};

/** Every string of a block (search index, link check). */
export function blockTexts(b: HelpBlock): string[] {
  const title = 'title' in b && b.title ? [b.title] : [];
  switch (b.kind) {
    case 'p':
      return [b.text];
    case 'steps':
    case 'list':
    case 'flow':
      return [...title, ...b.items];
    case 'note':
      return [...title, b.text];
    case 'fields':
      return [...title, ...b.items.flatMap((i) => [i.name, i.desc, ...(i.example ? [i.example] : [])])];
    case 'statuses':
      return [...title, ...b.items.flatMap((i) => [i.name, i.desc])];
    case 'table':
      return [...title, ...b.head, ...b.rows.flat()];
    case 'faq':
      return [...title, ...b.items.flatMap((i) => [i.q, i.a])];
  }
}

const taskTexts = (t: HelpTask) => [t.title, ...t.steps, ...(t.note ? [t.note] : [])];
const partTexts = (p: HelpPart) => [
  p.title,
  p.summary,
  ...p.blocks.flatMap(blockTexts),
  ...(p.tasks ?? []).flatMap(taskTexts),
  ...(p.keywords ?? []),
];

/** Every text an entity shows (the links in them are checked, the words of them are searched). */
export function entityTexts(e: Entity): string[] {
  if (e.kind === 'guide') {
    const g = e.guide;
    return [g.title, g.summary, ...g.blocks.flatMap(blockTexts), ...(g.tasks ?? []).flatMap(taskTexts)];
  }
  const t = e.topic;
  return [
    t.section,
    t.summary,
    ...t.intro.flatMap(blockTexts),
    ...(t.tabs ?? []).flatMap(partTexts),
    ...(t.parts ?? []).flatMap(partTexts),
    ...t.tasks.flatMap(taskTexts),
    ...(t.faq ?? []).flatMap((f) => [f.q, f.a]),
    ...(t.pitfalls ?? []),
  ];
}

/** The anchors of an entity in reading order: section anchors, tabs, parts, tasks (of the topic, then of each tab / part). */
export function anchorsOf(e: Entity): AnchorInfo[] {
  const out: AnchorInfo[] = [];
  const tasks = (list: HelpTask[] | undefined, parent?: string, parentKind?: 'tab' | 'part') =>
    (list ?? []).forEach((task) =>
      out.push({ id: task.id, kind: 'task', title: task.title, task, parent, parentKind }),
    );
  if (e.kind === 'guide') {
    tasks(e.guide.tasks);
    return out;
  }
  const t = e.topic;
  out.push({ id: 'intro', kind: 'section', title: SECTION_TITLE.intro });
  (t.tabs ?? []).forEach((p) => {
    out.push({ id: p.id, kind: 'tab', title: p.title, part: p });
    tasks(p.tasks, p.id, 'tab');
  });
  (t.parts ?? []).forEach((p) => {
    out.push({ id: p.id, kind: 'part', title: p.title, part: p });
    tasks(p.tasks, p.id, 'part');
  });
  out.push({ id: 'tasks', kind: 'section', title: SECTION_TITLE.tasks });
  tasks(t.tasks);
  if (t.faq?.length) out.push({ id: 'faq', kind: 'section', title: SECTION_TITLE.faq });
  if (t.pitfalls?.length) out.push({ id: 'pitfalls', kind: 'section', title: SECTION_TITLE.pitfalls });
  return out;
}

export interface Registry {
  topics: HelpTopic[];
  guides: HelpGuide[];
  glossary: GlossaryTerm[];
  entity(slug: string): Entity | undefined;
  topic(slug: string): HelpTopic | undefined;
  guide(slug: string): HelpGuide | undefined;
  /** An anchor of an entity (tab, part, task or section), if it exists. */
  anchor(slug: string, id: string): AnchorInfo | undefined;
  anchors(slug: string): AnchorInfo[];
  /** Spelled title of a link target: «Payments» or «Payments › Receipts». */
  titleOf(slug: string, anchor?: string): string | undefined;
  /** The menu group a topic lives in. */
  groupOf(slug: string): string | undefined;
  iconOf(slug: string): LucideIcon | undefined;
  problems: string[];
}

interface Nav {
  groups: typeof navGroups;
  flat: typeof navFlat;
}

export function buildRegistry(mods: ContentModule[], nav: Nav = { groups: navGroups, flat: navFlat }): Registry {
  const problems: string[] = [];
  const bad = (msg: string) => problems.push(msg);

  const navIndex = new Map(nav.flat.map(([section, icon, slug], i) => [slug, { section, icon, i }]));
  const groupOf = new Map<string, string>();
  for (const [group, items] of nav.groups) for (const [, , slug] of items) groupOf.set(slug, group);

  const topicMap = new Map<string, HelpTopic>();
  const guideMap = new Map<string, HelpGuide>();
  const glossary: GlossaryTerm[] = [];
  for (const m of mods) {
    for (const t of m.topics ?? []) {
      if (topicMap.has(t.slug)) bad(`topic «${t.slug}» is defined twice`);
      topicMap.set(t.slug, t);
    }
    for (const g of m.guides ?? []) {
      if (guideMap.has(g.slug)) bad(`guide «${g.slug}» is defined twice`);
      guideMap.set(g.slug, g);
    }
    glossary.push(...(m.glossary ?? []));
  }

  // menu order for topics; anything the menu does not know goes last (and is reported)
  const topics = [...topicMap.values()].sort(
    (a, b) => (navIndex.get(a.slug)?.i ?? 1e6) - (navIndex.get(b.slug)?.i ?? 1e6),
  );
  const guides = [...guideMap.values()];
  glossary.sort((a, b) => a.term.localeCompare(b.term, 'fa'));

  const entityOf = (slug: string): Entity | undefined => {
    const topic = topicMap.get(slug);
    if (topic) return { kind: 'topic', topic };
    const guide = guideMap.get(slug);
    return guide ? { kind: 'guide', guide } : undefined;
  };
  const anchorCache = new Map<string, Map<string, AnchorInfo>>();
  const anchorMap = (slug: string) => {
    let m = anchorCache.get(slug);
    if (!m) {
      m = new Map();
      const e = entityOf(slug);
      if (e) for (const a of anchorsOf(e)) if (!m.has(a.id)) m.set(a.id, a);
      anchorCache.set(slug, m);
    }
    return m;
  };
  const titleOf = (slug: string, anchor?: string) => {
    const e = entityOf(slug);
    if (!e) return undefined;
    const base = e.kind === 'topic' ? e.topic.section : e.guide.title;
    const a = anchor ? anchorMap(slug).get(anchor) : undefined;
    return a ? `${base} › ${a.title}` : base;
  };

  // ---- checks -------------------------------------------------------------------------------------------------------
  for (const [slug, { section }] of navIndex) {
    const t = topicMap.get(slug);
    if (!t) bad(`menu entry «${section}» (${slug}) has no help topic`);
    else if (t.section !== section) bad(`topic «${slug}»: section «${t.section}» is not the menu label «${section}»`);
  }
  for (const t of topics) if (!navIndex.has(t.slug)) bad(`topic «${t.slug}» matches no menu entry`);
  for (const g of guides) if (navIndex.has(g.slug)) bad(`guide «${g.slug}» collides with a menu slug`);
  for (const slug of [...topicMap.keys(), ...guideMap.keys()])
    if (!KEBAB.test(slug)) bad(`slug «${slug}» is not kebab-case`);

  const checkBlocks = (where: string, blocks: HelpBlock[]) => {
    for (const b of blocks) {
      const empty = (n: number) => n === 0 && bad(`${where}: an empty «${b.kind}» block`);
      if (b.kind === 'steps' || b.kind === 'list' || b.kind === 'flow') empty(b.items.length);
      if (b.kind === 'fields' || b.kind === 'statuses' || b.kind === 'faq') empty(b.items.length);
      if (b.kind === 'table') {
        empty(b.rows.length);
        b.rows.forEach(
          (r, i) =>
            r.length !== b.head.length &&
            bad(`${where}: table row ${i + 1} has ${r.length} cells, head has ${b.head.length}`),
        );
      }
      if (b.kind === 'flow' && b.items.length < 2) bad(`${where}: a flow needs at least two stages`);
      for (const s of blockTexts(b)) if (!s.trim()) bad(`${where}: a blank text in a «${b.kind}» block`);
    }
  };
  const checkTasks = (where: string, list: HelpTask[] | undefined) => {
    for (const t of list ?? []) {
      if (!KEBAB.test(t.id)) bad(`${where}: task id «${t.id}» is not kebab-case`);
      if (!t.title.trim()) bad(`${where}: task «${t.id}» has no title`);
      if (t.steps.length === 0) bad(`${where}: task «${t.id}» has no steps`);
    }
  };
  const checkPart = (where: string, p: HelpPart) => {
    if (!KEBAB.test(p.id)) bad(`${where}: part id «${p.id}» is not kebab-case`);
    if (!p.title.trim() || !p.summary.trim()) bad(`${where}: «${p.id}» needs a title and a summary`);
    if (p.blocks.length === 0) bad(`${where}: «${p.id}» has no content`);
    checkBlocks(`${where}/${p.id}`, p.blocks);
    checkTasks(`${where}/${p.id}`, p.tasks);
  };
  for (const t of topics) {
    const where = `topic ${t.slug}`;
    if (!t.summary.trim()) bad(`${where}: no summary`);
    if (t.intro.length === 0) bad(`${where}: no intro`);
    if (t.tasks.length === 0) bad(`${where}: no tasks`);
    checkBlocks(`${where}/intro`, t.intro);
    checkTasks(where, t.tasks);
    (t.tabs ?? []).forEach((p) => checkPart(where, p));
    (t.parts ?? []).forEach((p) => checkPart(where, p));
    const seen = new Set<string>();
    for (const a of anchorsOf({ kind: 'topic', topic: t })) {
      if (seen.has(a.id)) bad(`${where}: anchor «${a.id}» is used twice`);
      seen.add(a.id);
    }
    for (const r of t.related ?? []) if (!entityOf(r)) bad(`${where}: related «${r}» does not exist`);
  }
  for (const g of guides) {
    const where = `guide ${g.slug}`;
    if (!g.title.trim() || !g.summary.trim()) bad(`${where}: needs a title and a summary`);
    if (g.blocks.length === 0) bad(`${where}: no content`);
    checkBlocks(where, g.blocks);
    checkTasks(where, g.tasks);
    for (const r of g.related ?? []) if (!entityOf(r)) bad(`${where}: related «${r}» does not exist`);
  }
  for (const term of glossary)
    for (const s of term.see ?? []) if (!entityOf(s)) bad(`glossary «${term.term}»: see «${s}» does not exist`);
  const checkLinks = (where: string, e: Entity) => {
    for (const text of entityTexts(e))
      for (const { slug, anchor } of linksIn(text)) {
        if (!entityOf(slug)) bad(`${where}: link to unknown «${slug}»`);
        else if (anchor && !anchorMap(slug).has(anchor)) bad(`${where}: link to unknown anchor «${slug}#${anchor}»`);
      }
  };
  for (const t of topics) checkLinks(`topic ${t.slug}`, { kind: 'topic', topic: t });
  for (const g of guides) checkLinks(`guide ${g.slug}`, { kind: 'guide', guide: g });
  for (const term of glossary)
    for (const { slug, anchor } of linksIn(term.def)) {
      if (!entityOf(slug)) bad(`glossary «${term.term}»: link to unknown «${slug}»`);
      else if (anchor && !anchorMap(slug).has(anchor))
        bad(`glossary «${term.term}»: unknown anchor «${slug}#${anchor}»`);
    }

  return {
    topics,
    guides,
    glossary,
    entity: entityOf,
    topic: (slug) => topicMap.get(slug),
    guide: (slug) => guideMap.get(slug),
    anchor: (slug, id) => anchorMap(slug).get(id),
    anchors: (slug) => [...anchorMap(slug).values()],
    titleOf,
    groupOf: (slug) => groupOf.get(slug),
    iconOf: (slug) => navIndex.get(slug)?.icon,
    problems,
  };
}

const modules = import.meta.glob<ContentModule>('./content/*.ts', { eager: true });
export const registry: Registry = buildRegistry(
  Object.keys(modules)
    .sort()
    .map((k) => modules[k]),
);

// ---- deep links -------------------------------------------------------------------------------------------------------------
export const HELP_PATH = '#/help';

/** `#/help?topic=<slug>&anchor=<id>` — a topic, a guide, or an anchor inside one. */
export function helpHref(slug?: string, anchor?: string): string {
  if (!slug) return HELP_PATH;
  const q = new URLSearchParams({ topic: slug });
  if (anchor) q.set('anchor', anchor);
  return `${HELP_PATH}?${q.toString()}`;
}
