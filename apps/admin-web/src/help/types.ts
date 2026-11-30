// Help Center («راهنما») content schema. Content is plain typed data (no Markdown, no HTML): the renderer owns every pixel,
// the search indexes every string, and the tests can prove that every menu entry and every tab has its help.
// Authoring rules and the inline markup are described in ./README.md.

/** Inline text: **bold**, `code`, «UI label», [[slug]] / [[slug#anchor]] / [[slug|label]] / [[slug#anchor|label]] links. */
export type HelpText = string;

export type HelpTone = 'tip' | 'info' | 'warn' | 'danger';
export type BadgeTone = 'ok' | 'wn' | 'bd' | 'in' | 'mu';

export type HelpBlock =
  /** A paragraph. */
  | { kind: 'p'; text: HelpText }
  /** A numbered procedure (each item is one action). */
  | { kind: 'steps'; title?: HelpText; items: HelpText[] }
  /** A bulleted list. */
  | { kind: 'list'; title?: HelpText; items: HelpText[] }
  /** A call-out: tip (good practice), info (background), warn (easy mistake), danger (irreversible / money / security). */
  | { kind: 'note'; tone: HelpTone; title?: HelpText; text: HelpText }
  /** Fields of a form or columns of a table: what each one means and what to enter. */
  | { kind: 'fields'; title?: HelpText; items: { name: HelpText; desc: HelpText; example?: string }[] }
  /** Status badges the screen shows and what each means. */
  | { kind: 'statuses'; title?: HelpText; items: { name: HelpText; tone?: BadgeTone; desc: HelpText }[] }
  /** A short chain of stages (rendered as arrows): a lifecycle or a pipeline. */
  | { kind: 'flow'; title?: HelpText; items: HelpText[] }
  /** A small grid (permission matrix, comparison). The first column is the row header. */
  | { kind: 'table'; title?: HelpText; head: HelpText[]; rows: HelpText[][] }
  /** Questions and answers. */
  | { kind: 'faq'; title?: HelpText; items: { q: HelpText; a: HelpText }[] };

/** «چطور …؟» — one job the admin comes to the screen for, step by step. */
export interface HelpTask {
  /** Stable kebab-case id, unique inside its topic (deep link: #/help?topic=<slug>&anchor=<id>). */
  id: string;
  title: HelpText;
  steps: HelpText[];
  /** Optional closing remark: the result, what to check, or what not to do. */
  note?: HelpText;
}

/** One tab of a hub, or one drawer / dialog / panel inside a screen. */
export interface HelpPart {
  /** For a tab: exactly the id used in the URL (`?tab=<id>`). For a drawer or panel: a stable kebab-case id. */
  id: string;
  /** The label exactly as the UI shows it. */
  title: string;
  /** One sentence: what this tab / drawer is for. */
  summary: HelpText;
  blocks: HelpBlock[];
  tasks?: HelpTask[];
  /** Permission area when it differs from the topic's (e.g. the store hub tabs). */
  area?: string;
  /** Tabs only: other `?tab=` values that also belong to this tab (sub-tabs inside it). */
  urlTabs?: string[];
  /** Drawers only: query parameters of the URL that open it (`#/panels?detail=<id>`). */
  urlParams?: string[];
  keywords?: string[];
}

/** The help of one admin screen (one menu entry). */
export interface HelpTopic {
  /** The menu slug from app/adminNav.ts (the URL hash, e.g. 'payments'). */
  slug: string;
  /** The Persian section key exactly as in app/adminNav.ts (also the screen title). */
  section: string;
  /** One sentence: what the screen is for. Shown in cards, search results and the panel header. */
  summary: HelpText;
  /** What the screen is, when to use it and how it fits the whole system. */
  intro: HelpBlock[];
  /** Hub tabs, in the order the UI shows them; ids must match the hub's `?tab=` values. */
  tabs?: HelpPart[];
  /** Drawers, dialogs and sub-panels worth explaining on their own. */
  parts?: HelpPart[];
  /** The common jobs on this screen, step by step. */
  tasks: HelpTask[];
  faq?: { q: HelpText; a: HelpText }[];
  /** Mistakes to avoid and non-obvious behaviour. */
  pitfalls?: HelpText[];
  /** Slugs of related topics or guides. */
  related?: string[];
  /** Extra search terms: synonyms, English terms, old names. */
  keywords?: string[];
}

/** A cross-cutting guide that is not one screen (getting started, concepts, roles, …). */
export interface HelpGuide {
  /** kebab-case slug, must not collide with a menu slug. */
  slug: string;
  title: string;
  summary: HelpText;
  /** lucide icon name used on the help-center card (see help/icons.ts). */
  icon: string;
  blocks: HelpBlock[];
  tasks?: HelpTask[];
  related?: string[];
  keywords?: string[];
}

export interface GlossaryTerm {
  /** The Persian term as the UI uses it. */
  term: string;
  /** The English / technical name, if any. */
  en?: string;
  def: HelpText;
  /** Related topic or guide slugs. */
  see?: string[];
}
