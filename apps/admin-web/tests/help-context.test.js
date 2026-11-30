// «Which help belongs to what is on screen?» against the real content: every hub tab of the real menu resolves to its own
// help, a drawer's URL resolves to that drawer's help, and a role never lands on a tab it cannot open.
import { describe, expect, it } from 'vitest';
import { parseHash, sameTarget, screenTarget } from '../src/help/context.ts';
import { registry } from '../src/help/registry.ts';
import { SCREEN_TABS } from '../src/app/screenTabs.ts';

describe('help context', () => {
  it('reads a hash into a slug and a query; an empty hash is the dashboard', () => {
    const { slug, params } = parseHash('#/payments?tab=sms&x=1');
    expect(slug).toBe('payments');
    expect(params.get('tab')).toBe('sms');
    expect(parseHash('').slug).toBe('home');
    expect(parseHash('#/').slug).toBe('home');
  });

  it('follows every tab of every hub to that tab’s own help', () => {
    for (const [slug, ids] of Object.entries(SCREEN_TABS))
      for (const id of ids) {
        const target = screenTarget(`#/${slug}?tab=${id}`, registry);
        expect(target, `${slug}?tab=${id}`).toEqual({ slug, anchor: id });
        expect(registry.anchor(target.slug, target.anchor), `${slug}#${id}`).toBeTruthy();
      }
  });

  it('shows the first tab when the URL names none or an unknown one', () => {
    for (const [slug, ids] of Object.entries(SCREEN_TABS)) {
      expect(screenTarget(`#/${slug}`, registry).anchor, slug).toBe(ids[0]);
      expect(screenTarget(`#/${slug}?tab=nope`, registry).anchor, slug).toBe(ids[0]);
    }
  });

  it('keeps a screen without tabs on the screen itself', () => {
    expect(screenTarget('#/orders', registry)).toEqual({ slug: 'orders', anchor: undefined });
  });

  it('treats the sub-tabs of a tab as that tab', () => {
    const tab = registry.topic('panel-ops').tabs.find((t) => t.urlTabs?.length);
    expect(tab, 'panel-ops declares a tab with sub-tabs').toBeTruthy();
    for (const sub of tab.urlTabs) expect(screenTarget(`#/panel-ops?tab=${sub}`, registry).anchor, sub).toBe(tab.id);
  });

  it('never lands on a tab the role may not open', () => {
    // a role that may only work with resellers: the store hub opens on its first tab it may see
    const allowed = (area) => !area || area === 'resellers';
    for (const tab of ['panels', 'volume', 'prices', 'notices'])
      expect(screenTarget(`#/stores?tab=${tab}`, registry, allowed).anchor, tab).toBe('stores');
    expect(screenTarget('#/stores?tab=resellers', registry, allowed).anchor).toBe('resellers');
  });

  it('resolves a drawer opened by the URL to that drawer’s help', () => {
    expect(screenTarget('#/panels?add=1', registry)).toEqual({ slug: 'panels', anchor: 'panel-drawer' });
    expect(screenTarget('#/panels?detail=abc', registry)).toEqual({ slug: 'panels', anchor: 'panel-ops-drawer' });
  });

  it('answers the Help Center itself and unknown hashes', () => {
    expect(screenTarget('#/help', registry)).toEqual({ slug: 'getting-started' });
    expect(screenTarget('#/help?topic=payments&anchor=receipts', registry)).toEqual({
      slug: 'payments',
      anchor: 'receipts',
    });
    // an unknown hash shows the dashboard (adminNav.fromHash), so its help is the dashboard's
    expect(screenTarget('#/no-such-screen', registry).slug).toBe('home');
  });

  it('compares targets by slug and anchor', () => {
    expect(sameTarget({ slug: 'a', anchor: 'b' }, { slug: 'a', anchor: 'b' })).toBe(true);
    expect(sameTarget({ slug: 'a' }, { slug: 'a', anchor: 'b' })).toBe(false);
    expect(sameTarget(null, undefined)).toBe(true);
  });
});
