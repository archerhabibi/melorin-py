// Inline markup of Help Center text (see ./README.md). Pure: no React, no registry — the renderer (inline.tsx) and the search
// index both start from these tokens, so what the admin reads and what the search finds can never drift apart.

export type InlineToken =
  | { t: 'text'; v: string }
  | { t: 'b'; v: InlineToken[] }
  | { t: 'code'; v: string }
  | { t: 'ui'; v: string }
  | { t: 'link'; slug: string; anchor?: string; label?: string };

// Order matters: **bold** first (it may wrap the other forms), then `code`, «label», [[link]].
const INLINE = /\*\*(.+?)\*\*|`([^`\n]+)`|«([^»\n]+)»|\[\[([^\]\n]+)\]\]/g;

export function parseInline(text: string): InlineToken[] {
  const out: InlineToken[] = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ t: 'text', v: text.slice(last, at) });
    if (m[1] !== undefined) out.push({ t: 'b', v: parseInline(m[1]) });
    else if (m[2] !== undefined) out.push({ t: 'code', v: m[2] });
    else if (m[3] !== undefined) out.push({ t: 'ui', v: m[3] });
    else if (m[4] !== undefined) out.push(parseLink(m[4]));
    last = at + m[0].length;
  }
  if (last < text.length) out.push({ t: 'text', v: text.slice(last) });
  return out;
}

/** `slug`, `slug#anchor`, `slug|label`, `slug#anchor|label`. */
export function parseLink(inner: string): InlineToken & { t: 'link' } {
  const bar = inner.indexOf('|');
  const target = (bar < 0 ? inner : inner.slice(0, bar)).trim();
  const label = bar < 0 ? undefined : inner.slice(bar + 1).trim() || undefined;
  const hash = target.indexOf('#');
  const slug = hash < 0 ? target : target.slice(0, hash);
  const anchor = hash < 0 ? undefined : target.slice(hash + 1) || undefined;
  return { t: 'link', slug, anchor, label };
}

/** Every `[[…]]` target a text points at (for the link check in the tests). */
export function linksIn(text: string): { slug: string; anchor?: string }[] {
  const found: { slug: string; anchor?: string }[] = [];
  const walk = (tokens: InlineToken[]) => {
    for (const t of tokens) {
      if (t.t === 'link') found.push({ slug: t.slug, anchor: t.anchor });
      else if (t.t === 'b') walk(t.v);
    }
  };
  walk(parseInline(text));
  return found;
}

/** The text without markup. A link without its own label is spelled by `resolve` (the target's title) or by its slug. */
export function plainText(text: string, resolve?: (slug: string, anchor?: string) => string | undefined): string {
  const flat = (tokens: InlineToken[]): string =>
    tokens
      .map((t) => {
        switch (t.t) {
          case 'text':
          case 'code':
          case 'ui':
            return t.v;
          case 'b':
            return flat(t.v);
          case 'link':
            return t.label ?? resolve?.(t.slug, t.anchor) ?? t.slug;
        }
      })
      .join('');
  return flat(parseInline(text));
}
