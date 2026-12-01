// «Which help belongs to what is on screen?» — pure resolution of a location hash to a help target.
import type { HelpTarget } from './helpStore.ts';
import type { Registry } from './registry.ts';

/** `#/payments?tab=sms` -> slug `payments` and its query. An empty hash is the dashboard. */
export function parseHash(hash: string) {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?');
  return { slug: path || 'home', params: new URLSearchParams(query) };
}

/**
 * The help of the current screen: its topic, narrowed to the drawer the URL opens or to the active tab. `allowed` tells which
 * permission areas the admin may open, because a hub without `?tab=` shows the first tab the role may see.
 */
export function screenTarget(
  hash: string,
  reg: Registry,
  allowed: (area?: string) => boolean = () => true,
): HelpTarget {
  const { slug, params } = parseHash(hash);
  if (slug === 'help') {
    const topic = params.get('topic');
    return topic ? { slug: topic, anchor: params.get('anchor') ?? undefined } : { slug: 'getting-started' };
  }
  // an unknown hash shows the dashboard (adminNav.fromHash), so its help is the dashboard's too
  const topic = reg.topic(slug) ?? reg.topic('home');
  if (!topic) return { slug };
  const part = topic.parts?.find((p) => p.urlParams?.some((key) => params.get(key)));
  if (part) return { slug: topic.slug, anchor: part.id };
  const tab = params.get('tab') ?? '';
  const tabs = (topic.tabs ?? []).filter((t) => allowed(t.area));
  const active = tabs.find((t) => t.id === tab || t.urlTabs?.includes(tab)) ?? tabs[0];
  return { slug: topic.slug, anchor: active?.id };
}

export const sameTarget = (a?: HelpTarget | null, b?: HelpTarget | null) =>
  a?.slug === b?.slug && a?.anchor === b?.anchor;
