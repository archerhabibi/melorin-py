// The contextual help panel. On a wide screen it docks beside the page (the page stays usable, so the admin can follow the
// steps while working, even with a drawer open); on a narrow one it is a modal sheet. It follows the screen, the tab and
// the open drawer until the admin navigates inside the help.
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import { BookOpen, ChevronRight, CircleHelp, Maximize2, Pin, X } from 'lucide-react';
import { can } from '../app/adminAccess.ts';
import { backdropProps, useDialog } from '../shared/useDialog.ts';
import { sameTarget, screenTarget } from './context.ts';
import { backHelp, closeHelp, openHelp, useHelpState } from './helpStore.ts';
import type { HelpTarget } from './helpStore.ts';
import { HelpSearch } from './HelpSearch.tsx';
import { HelpTopicView } from './HelpTopicView.tsx';
import { openScreen } from './openScreen.ts';
import { HelpNavContext } from './RichText.tsx';
import { HELP_PATH, helpHref, registry } from './registry.ts';
import './help.css';

/** The width from which the panel docks beside the page instead of covering it. */
export const DOCK_QUERY = '(min-width: 1360px)';

export function useMediaQuery(query: string) {
  return useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia?.(query);
      mq?.addEventListener?.('change', notify);
      return () => mq?.removeEventListener?.('change', notify);
    },
    () => window.matchMedia?.(query).matches ?? false,
    () => false,
  );
}

export interface HelpPanelProps {
  perms?: string[];
  role?: string | null;
  /**
   * Opened before sign-in (the sign-in and invitation pages). Nothing in it may leave the page the visitor is on: the
   * invitation token and the half-finished set-up live in that page's memory and URL, so the links to the Help Center,
   * the «go to the screen» buttons and the F1 hint (the shell's keys are not there) are not shown.
   */
  standalone?: boolean;
}

const titleOf = (t: HelpTarget) =>
  t.slug === 'glossary' ? 'واژه‌نامه' : (registry.titleOf(t.slug, t.anchor) ?? 'راهنما');

function Body({ perms, role, docked, standalone }: HelpPanelProps & { docked: boolean }) {
  const s = useHelpState();
  const [query, setQuery] = useState('');
  const scroller = useRef<HTMLDivElement>(null);
  const allowed = (area?: string) => !area || perms === undefined || can(perms, area);
  const context = s.scope ?? screenTarget(s.location, registry, allowed);
  const target = s.target ?? context;
  // before sign-in there is no screen the admin is «on» (the context would be the dashboard), so nothing to follow back to
  const away = !standalone && s.target !== null && !sameTarget(s.target, context);
  // a new target (or the same one asked for again) starts from a fresh view at the top
  const key = `${target.slug}#${target.anchor ?? ''}#${s.seq}`;
  useEffect(() => {
    if (scroller.current && !target.anchor) scroller.current.scrollTop = 0;
  }, [key, target.anchor]);
  // asking for help (a drawer's button, F1) always shows the help, not an old search
  useEffect(() => setQuery(''), [s.seq]);

  const navigate = (t: HelpTarget) => {
    setQuery('');
    openHelp(t);
  };
  const leave = () => {
    if (!docked) closeHelp();
  };

  return (
    <>
      <header className="help-bar">
        {s.back.length > 0 ? (
          <button type="button" className="btn btn-g !px-2" aria-label="بازگشت" title="بازگشت" onClick={backHelp}>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        ) : (
          <CircleHelp size={19} aria-hidden="true" />
        )}
        <h2>
          <small>راهنما</small>
          <span>{titleOf(target)}</span>
        </h2>
        {!standalone && (
          <a
            className="btn btn-g !px-2"
            href={helpHref(target.slug, target.anchor)}
            aria-label="نمایش در مرکز راهنما"
            title="نمایش تمام‌صفحه در مرکز راهنما"
            onClick={closeHelp}
          >
            <Maximize2 size={15} aria-hidden="true" />
          </a>
        )}
        <button
          type="button"
          className="btn btn-g !px-2"
          aria-label="بستن راهنما"
          title="بستن (Esc)"
          onClick={closeHelp}
        >
          <X size={16} aria-hidden="true" />
        </button>
      </header>
      <div className="help-barsearch">
        <HelpSearch query={query} onQuery={setQuery} onPick={navigate} />
      </div>
      <div ref={scroller} className="help-scroll" hidden={query.trim().length > 0}>
        {away && (
          <button type="button" className="help-follow" onClick={() => openHelp(null)}>
            <Pin size={13} aria-hidden="true" />
            برگشت به راهنمای آنچه الان باز است: <b>{titleOf(context)}</b>
          </button>
        )}
        <HelpNavContext.Provider value={navigate}>
          <HelpTopicView
            key={key}
            idPrefix="help-panel"
            target={target}
            perms={perms}
            role={role}
            onNavigate={navigate}
            onOpenScreen={
              standalone
                ? undefined
                : (slug, tab) => {
                    leave();
                    void openScreen(slug, tab);
                    // keep following the admin to where the button took them
                    if (docked) openHelp(null);
                  }
            }
          />
        </HelpNavContext.Provider>
      </div>
      {!standalone && (
        <footer className="help-foot">
          <a href={HELP_PATH} onClick={closeHelp}>
            <BookOpen size={14} aria-hidden="true" />
            مرکز راهنما و همهٔ آموزش‌ها
          </a>
          <span className="help-foot-keys">
            باز و بسته: <kbd dir="ltr">F1</kbd> یا <kbd dir="ltr">?</kbd>
          </span>
        </footer>
      )}
    </>
  );
}

function Docked({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    // the page makes room (help.css) while the panel is docked
    document.documentElement.dataset.helpDocked = 'true';
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus({ preventScroll: true });
    return () => {
      delete document.documentElement.dataset.helpDocked;
      if (previous && document.contains(previous)) previous.focus?.({ preventScroll: true });
    };
  }, []);
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'Escape') return;
    e.preventDefault();
    e.stopPropagation(); // an open drawer under the panel must not close too
    closeHelp();
  };
  return (
    // Escape inside the panel closes it; the panel itself is not a control
    // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <aside ref={ref} tabIndex={-1} className="help-panel help-dock" aria-label="راهنما" dir="rtl" onKeyDown={onKeyDown}>
      {children}
    </aside>
  );
}

function Sheet({ children }: { children: ReactNode }) {
  const ref = useDialog(closeHelp);
  return (
    <div className="fixed inset-0 z-50">
      <div className="pv-fade absolute inset-0 bg-black/55" {...backdropProps(closeHelp)} />
      <div
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="راهنما"
        data-help-panel=""
        dir="rtl"
        className="help-panel help-sheet"
      >
        {children}
      </div>
    </div>
  );
}

export default function HelpPanel(props: HelpPanelProps) {
  const docked = useMediaQuery(DOCK_QUERY);
  const Frame = docked ? Docked : Sheet;
  return (
    <Frame>
      <Body {...props} docked={docked} />
    </Frame>
  );
}
