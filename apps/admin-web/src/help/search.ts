// Persian-aware search over the whole Help Center (topics, tabs, drawers, tasks, FAQs, pitfalls, guides, glossary). No library:
// the corpus is a few hundred entries, so a prefix index with weights is both fast and predictable.
//   - Arabic ي ك, آ/أ/إ, ZWNJ, digits (Persian / Arabic-Indic / Latin) and diacritics are folded, so «سفارش‌ها» finds «سفارش ها».
//   - every query word must match (prefix of a word) somewhere in an entry; titles outweigh keywords outweigh body text.
//   - when nothing matches, words are corrected against the vocabulary (edit distance) and the search runs once more.
//   - `nearby()` is the fallback for a longer question that still finds nothing: entries that match SOME of the words,
//     the ones matching most first (a person typing «کوپن چندبار» should still land on the coupons screen).
import { plainText } from './inline.ts';
import { registry as defaultRegistry } from './registry.ts';
import type { Registry } from './registry.ts';
import type { HelpBlock, HelpPart, HelpTask } from './types.ts';
import { blockTexts } from './registry.ts';

export function normalizeFa(input: string): string {
  return input
    .replace(/[يى]/g, 'ی') // ي ى -> ی
    .replace(/ك/g, 'ک') // ك -> ک
    .replace(/[آأإ]/g, 'ا') // آ أ إ -> ا
    .replace(/[ۀة]/g, 'ه') // ۀ ة -> ه
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[ً-ٰٟـ‍‎‏]/g, '') // diacritics, tatweel, joiners, direction marks
    .replace(/‌/g, ' ') // ZWNJ
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim();
}

const words = (s: string) => (s ? s.split(' ') : []);

export type EntryKind = 'topic' | 'tab' | 'part' | 'task' | 'faq' | 'pitfall' | 'guide' | 'term';

export interface SearchEntry {
  kind: EntryKind;
  title: string;
  /** where it lives, e.g. «پرداخت‌ها › رسیدها» */
  crumb: string;
  slug: string;
  anchor?: string;
  /** glossary term (opens the glossary) */
  term?: string;
  /** plain text shown as the result snippet source */
  text: string;
  /** folded title / keywords / body for matching */
  t: string;
  k: string;
  b: string;
}

export interface SearchHit {
  entry: SearchEntry;
  score: number;
  snippet: string;
  /** true for a fallback hit that matches only some of the query's words (see `nearby`) */
  near?: boolean;
}

const KIND_BOOST: Record<EntryKind, number> = {
  topic: 14,
  guide: 12,
  tab: 9,
  part: 8,
  task: 7,
  term: 6,
  faq: 3,
  pitfall: 1,
};

/** How much of a match counts for each kind: a glossary line or a pitfall must not outrank the screen it is about. */
const KIND_WEIGHT: Record<EntryKind, number> = {
  topic: 1,
  guide: 1,
  tab: 1,
  part: 1,
  task: 1,
  faq: 0.85,
  term: 0.6,
  pitfall: 0.6,
};

/** Join separate texts into one run of sentences (no doubled full stops, so the snippet splitter sees clean sentences). */
export function joinSentences(parts: string[]): string {
  return parts
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => (/[.؟?!؛:…]$/.test(p) ? p : `${p}.`))
    .join(' ');
}

export const KIND_LABEL: Record<EntryKind, string> = {
  topic: 'بخش',
  guide: 'آموزش',
  tab: 'تب',
  part: 'پنجره',
  task: 'کار',
  term: 'واژه',
  faq: 'پرسش',
  pitfall: 'نکته',
};

/** Where a hit leads: a glossary line opens the glossary on its term, everything else its topic / anchor. */
export const targetOf = ({ entry }: SearchHit): { slug: string; anchor?: string } =>
  entry.term ? { slug: 'glossary', anchor: entry.term } : { slug: entry.slug, anchor: entry.anchor };

export interface SearchIndex {
  entries: SearchEntry[];
  vocab: Set<string>;
  /** Every word must match (after one spelling correction). */
  search(query: string, limit?: number): SearchHit[];
  /** Fallback: entries that match some of the words of a multi-word query, most matched words first. */
  nearby(query: string, limit?: number): SearchHit[];
}

export function buildIndex(reg: Registry = defaultRegistry): SearchIndex {
  const entries: SearchEntry[] = [];
  const spell = (slug: string, anchor?: string) => reg.titleOf(slug, anchor);
  const plain = (s: string) => plainText(s, spell);
  const add = (e: Omit<SearchEntry, 't' | 'k' | 'b' | 'text'> & { text: string[]; keywords?: string[] }) => {
    const text = joinSentences(e.text.map(plain));
    entries.push({
      kind: e.kind,
      title: e.title,
      crumb: e.crumb,
      slug: e.slug,
      anchor: e.anchor,
      term: e.term,
      text,
      t: normalizeFa(plain(e.title)),
      k: normalizeFa((e.keywords ?? []).join(' ')),
      b: normalizeFa(text),
    });
  };
  const blockText = (blocks: HelpBlock[]) => blocks.flatMap(blockTexts);
  const task = (slug: string, crumb: string, t: HelpTask) =>
    add({ kind: 'task', title: t.title, crumb, slug, anchor: t.id, text: [...t.steps, ...(t.note ? [t.note] : [])] });
  const part = (slug: string, base: string, kind: 'tab' | 'part', p: HelpPart) => {
    add({
      kind,
      title: p.title,
      crumb: base,
      slug,
      anchor: p.id,
      text: [p.summary, ...blockText(p.blocks)],
      keywords: p.keywords,
    });
    (p.tasks ?? []).forEach((t) => task(slug, `${base} › ${p.title}`, t));
  };

  for (const t of reg.topics) {
    const crumb = reg.groupOf(t.slug) ?? 'راهنمای بخش‌ها';
    add({
      kind: 'topic',
      title: t.section,
      crumb,
      slug: t.slug,
      text: [t.summary, ...blockText(t.intro)],
      keywords: t.keywords,
    });
    (t.tabs ?? []).forEach((p) => part(t.slug, t.section, 'tab', p));
    (t.parts ?? []).forEach((p) => part(t.slug, t.section, 'part', p));
    t.tasks.forEach((k) => task(t.slug, t.section, k));
    (t.faq ?? []).forEach((f) =>
      add({ kind: 'faq', title: f.q, crumb: t.section, slug: t.slug, anchor: 'faq', text: [f.a] }),
    );
    (t.pitfalls ?? []).forEach((p) =>
      add({ kind: 'pitfall', title: plain(p), crumb: t.section, slug: t.slug, anchor: 'pitfalls', text: [] }),
    );
  }
  for (const g of reg.guides) {
    add({
      kind: 'guide',
      title: g.title,
      crumb: 'آموزش‌ها',
      slug: g.slug,
      text: [g.summary, ...blockText(g.blocks)],
      keywords: g.keywords,
    });
    (g.tasks ?? []).forEach((k) => task(g.slug, g.title, k));
  }
  for (const term of reg.glossary) {
    add({
      kind: 'term',
      title: term.en ? `${term.term} (${term.en})` : term.term,
      crumb: 'واژه‌نامه',
      slug: 'glossary',
      term: term.term,
      text: [term.def],
      keywords: term.en ? [term.en] : [],
    });
  }

  const vocab = new Set<string>();
  for (const e of entries) for (const w of words(`${e.t} ${e.k} ${e.b}`)) if (w.length > 2) vocab.add(w);

  const hasPrefix = (list: string[], q: string) => list.some((w) => w.startsWith(q));

  /** How well one query word matches one entry (0 = not at all). */
  const wordScore = (e: SearchEntry, q: string, tw: string[], kw: string[], bw: string[]): number => {
    if (tw.includes(q)) return 40;
    if (hasPrefix(tw, q)) return 28;
    if (kw.includes(q)) return 24;
    if (hasPrefix(kw, q)) return 18;
    if (bw.includes(q)) return 8;
    if (hasPrefix(bw, q)) return 5;
    if (q.length >= 3 && e.b.includes(q)) return 2;
    return 0;
  };

  const scoreEntry = (e: SearchEntry, qs: string[], tw: string[], kw: string[], bw: string[]): number => {
    let score = 0;
    for (const q of qs) {
      const s = wordScore(e, q, tw, kw, bw);
      if (s === 0) return 0; // every word must match
      score += s;
    }
    // the whole phrase in the title is the strongest signal
    if (qs.length > 1 && e.t.includes(qs.join(' '))) score += 30;
    return score * KIND_WEIGHT[e.kind] + KIND_BOOST[e.kind];
  };

  const snippetOf = (e: SearchEntry, qs: string[]): string => {
    const sentences = e.text.split(/(?<=[.؟!؛])\s+|\n/).filter(Boolean);
    const hit = sentences.find((s) => {
      const n = normalizeFa(s);
      return qs.some((q) => n.includes(q));
    });
    const s = (hit ?? sentences[0] ?? '').trim();
    return s.length > 150 ? `${s.slice(0, 147)}…` : s;
  };

  const run = (qs: string[], limit: number): SearchHit[] => {
    const hits: SearchHit[] = [];
    for (const e of entries) {
      const score = scoreEntry(e, qs, words(e.t), words(e.k), words(e.b));
      if (score > 0) hits.push({ entry: e, score, snippet: snippetOf(e, qs) });
    }
    return hits.sort((a, b) => b.score - a.score).slice(0, limit);
  };

  /** Question words and fillers that say nothing about the subject: «چطور کوپن را بسازم» is about «کوپن». */
  const FILLER = new Set(
    [
      'چطور',
      'چگونه',
      'چرا',
      'چه',
      'برای',
      'این',
      'است',
      'هست',
      'نیست',
      'کنم',
      'کنید',
      'میشه',
      'میشود',
      'یک',
      'همه',
    ].map(normalizeFa),
  );
  /** A word that matches only inside a longer word of the body (score 2) is too weak to suggest anything. */
  const NEAR_MIN = 5;

  const runNear = (qs: string[], limit: number): SearchHit[] => {
    const need = qs.filter((q) => q.length >= 3 && !FILLER.has(q));
    if (need.length < 2) return [];
    const hits: (SearchHit & { matched: number })[] = [];
    for (const e of entries) {
      const tw = words(e.t);
      const kw = words(e.k);
      const bw = words(e.b);
      let matched = 0;
      let sum = 0;
      const got: string[] = [];
      for (const q of need) {
        const s = wordScore(e, q, tw, kw, bw);
        if (s >= NEAR_MIN) {
          matched++;
          sum += s;
          got.push(q);
        }
      }
      if (matched === 0) continue;
      hits.push({
        entry: e,
        score: sum * KIND_WEIGHT[e.kind] + KIND_BOOST[e.kind],
        snippet: snippetOf(e, got),
        near: true,
        matched,
      });
    }
    return hits
      .sort((a, b) => b.matched - a.matched || b.score - a.score)
      .slice(0, limit)
      .map(({ matched: _matched, ...hit }) => hit);
  };

  const correct = (q: string): string => {
    if (q.length < 3 || [...vocab].some((w) => w.startsWith(q))) return q;
    const max = q.length >= 7 ? 2 : 1;
    let best = q;
    let bestD = max + 1;
    for (const w of vocab) {
      if (Math.abs(w.length - q.length) > max) continue;
      const d = editDistance(q, w.slice(0, q.length + max), max);
      if (d < bestD) {
        best = w;
        bestD = d;
      }
    }
    return best;
  };

  return {
    entries,
    vocab,
    search(query, limit = 30) {
      const qs = words(normalizeFa(query));
      if (qs.length === 0) return [];
      const direct = run(qs, limit);
      if (direct.length) return direct;
      const fixed = qs.map(correct);
      return fixed.join(' ') === qs.join(' ') ? [] : run(fixed, limit);
    },
    nearby(query, limit = 8) {
      return runNear(words(normalizeFa(query)), limit);
    },
  };
}

/** Levenshtein distance with an early exit once every cell exceeds `max`. */
export function editDistance(a: string, b: string, max = 3): number {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (cur[j] < rowMin) rowMin = cur[j];
    }
    if (rowMin > max) return max + 1;
    prev = cur;
  }
  return prev[b.length];
}

let shared: SearchIndex | undefined;
/** The index of the real registry (built once, on first use). */
export const helpIndex = (): SearchIndex => (shared ??= buildIndex());
export const searchHelp = (query: string, limit?: number): SearchHit[] => helpIndex().search(query, limit);

/** Fewer exact hits than this and the nearest entries are listed after them. */
const FEW_EXACT = 3;

/**
 * What a search box shows: the exact hits first; when there are only a few (or none) for a longer question, the nearest
 * entries after them, flagged `near`, so a natural question never ends on one odd hit or on an empty list.
 */
export function searchWithFallback(index: SearchIndex, query: string, limit = 30): SearchHit[] {
  const exact = index.search(query, limit);
  if (exact.length >= FEW_EXACT) return exact;
  const key = (h: SearchHit) => `${h.entry.kind}|${h.entry.slug}|${h.entry.anchor ?? ''}|${h.entry.term ?? ''}`;
  const seen = new Set(exact.map(key));
  const near = index.nearby(query, 8).filter((h) => !seen.has(key(h)));
  return [...exact, ...near].slice(0, limit);
}
export const searchHelpNear = (query: string, limit?: number): SearchHit[] =>
  searchWithFallback(helpIndex(), query, limit);
