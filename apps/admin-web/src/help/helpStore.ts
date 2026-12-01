// Open / closed state of the help panel. Deliberately free of content imports: the shell and every drawer use it, while the
// content (and its renderer) load only when somebody actually opens the help.
import { useEffect, useSyncExternalStore } from 'react';
import { LOCATION_EVENT } from '../shared/location.ts';

/** A topic or guide, optionally an anchor inside it (tab, drawer, task, section or glossary term). */
export interface HelpTarget {
  slug: string;
  anchor?: string;
}

export interface HelpState {
  open: boolean;
  /** What the panel shows. null = follow the admin: the open drawer if it declared its help, else the screen and tab. */
  target: HelpTarget | null;
  /** Earlier targets of this panel session (the «back» button). */
  back: (HelpTarget | null)[];
  /** Help of the topmost open drawer that declared one. */
  scope: HelpTarget | undefined;
  /** window.location.hash, kept fresh (tab switches included). */
  location: string;
  /** Bumps on every explicit request, so the panel returns to an anchor it already shows. */
  seq: number;
}

const here = () => (typeof window === 'undefined' ? '' : window.location.hash);
const initial = (): HelpState => ({ open: false, target: null, back: [], scope: undefined, location: here(), seq: 0 });

let state = initial();
const scopes: { target: HelpTarget }[] = [];
const listeners = new Set<() => void>();

const set = (patch: Partial<HelpState>) => {
  state = { ...state, ...patch };
  listeners.forEach((f) => f());
};
const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => {
    listeners.delete(f);
  };
};

export const getHelpState = () => state;
export const useHelpState = () => useSyncExternalStore(subscribe, getHelpState);

/** Show a topic / anchor in the panel (opening it), or — with no argument — whatever the admin is looking at. */
export function openHelp(target: HelpTarget | null = null) {
  const back = state.open && state.target !== target ? [...state.back, state.target] : state.open ? state.back : [];
  set({ open: true, target, back, seq: state.seq + 1 });
}

export function backHelp() {
  if (!state.back.length) return;
  set({ target: state.back[state.back.length - 1], back: state.back.slice(0, -1), seq: state.seq + 1 });
}

export const closeHelp = () => set({ open: false, target: null, back: [] });
export const toggleHelp = () => (state.open ? closeHelp() : openHelp());

/** Declare the help of an overlay; returns the remover. The last declared one wins. */
export function pushHelpScope(target: HelpTarget): () => void {
  const entry = { target };
  scopes.push(entry);
  set({ scope: target });
  return () => {
    const i = scopes.indexOf(entry);
    if (i >= 0) scopes.splice(i, 1);
    set({ scope: scopes[scopes.length - 1]?.target });
  };
}

/** While the calling component is mounted, «help for what I am looking at» means this target. */
export function useHelpScope(target: HelpTarget | undefined) {
  const slug = target?.slug;
  const anchor = target?.anchor;
  useEffect(() => (slug ? pushHelpScope({ slug, anchor }) : undefined), [slug, anchor]);
}

const sync = () => {
  if (state.location !== here()) set({ location: here() });
};
if (typeof window !== 'undefined') {
  window.addEventListener('hashchange', sync);
  window.addEventListener(LOCATION_EVENT, sync);
}

/** Tests only: back to a closed panel. */
export function resetHelpStore() {
  scopes.length = 0;
  set(initial());
}
