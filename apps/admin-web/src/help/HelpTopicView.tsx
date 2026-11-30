// One topic (screen), guide or the glossary — the body shared by the side panel and the full Help Center page.
// A screen with tabs reads like the screen itself: «نمای کلی» plus one view per tab, opened on the tab the admin is on.
import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ExternalLink, Search, TriangleAlert } from 'lucide-react';
import { can } from '../app/adminAccess.ts';
import { Blocks, Faq, TaskCard } from './blocks.tsx';
import { guideIcon } from './icons.ts';
import { plain, RichText } from './RichText.tsx';
import { registry, SECTION_TITLE } from './registry.ts';
import type { AnchorInfo } from './registry.ts';
import { ACCESS_SYMBOL, accessOf, areaLabel, areaOfSection, ROLE_KEYS, ROLE_LABEL } from './roles.ts';
import type { Access, RoleKey } from './roles.ts';
import { normalizeFa } from './search.ts';
import type { HelpTarget } from './helpStore.ts';
import type { HelpGuide, HelpPart, HelpTask, HelpTopic } from './types.ts';

export interface ViewerProps {
  /** The admin's permissions («payments:rw»); undefined while they load. */
  perms?: string[];
  /** The admin's role key, to point at their column. */
  role?: string | null;
  /** «برو به این صفحه»; without it (the help of a page before sign-in) the button is not shown. */
  onOpenScreen?: (slug: string, tab?: string) => void;
  onNavigate: (target: HelpTarget) => void;
  /** Prefix of the DOM ids: the panel and the page can be on screen together. */
  idPrefix: string;
}

const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView?.({ block: 'start' });

/** Which view of a topic holds an anchor: a tab id, or the overview. */
export function viewOf(anchor: AnchorInfo | undefined): string {
  if (anchor?.kind === 'tab') return anchor.id;
  if (anchor?.kind === 'task' && anchor.parent && anchor.parentKind === 'tab') return anchor.parent;
  return 'overview';
}

/** The folds that must be open so an anchor is visible. */
const openFor = (anchor: AnchorInfo | undefined) =>
  new Set(
    anchor?.kind === 'task'
      ? [anchor.id, ...(anchor.parent ? [anchor.parent] : [])]
      : anchor?.kind === 'part'
        ? [anchor.id]
        : [],
  );

function useFolds(initial: () => Set<string>) {
  const [open, setOpen] = useState(initial);
  const toggle = (id: string) =>
    setOpen((s) => {
      const next = new Set(s);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  return { open, toggle };
}
type Folds = ReturnType<typeof useFolds>;

function Tasks({ tasks, folds, idPrefix }: { tasks: HelpTask[]; folds: Folds; idPrefix: string }) {
  return (
    <div className="help-stack">
      {tasks.map((t) => (
        <TaskCard
          key={t.id}
          task={t}
          domId={`${idPrefix}-${t.id}`}
          open={folds.open.has(t.id)}
          onToggle={() => folds.toggle(t.id)}
        />
      ))}
    </div>
  );
}

function Related({ slugs, onNavigate }: { slugs?: string[]; onNavigate: ViewerProps['onNavigate'] }) {
  const known = (slugs ?? []).filter((s) => registry.entity(s));
  if (!known.length) return null;
  return (
    <section>
      <h3 className="help-h3">مرتبط</h3>
      <div className="help-chips">
        {known.map((slug) => (
          <button key={slug} type="button" className="help-chip" onClick={() => onNavigate({ slug })}>
            {registry.titleOf(slug)}
            <ArrowLeft size={13} aria-hidden="true" />
          </button>
        ))}
      </div>
    </section>
  );
}

export function accessFor(area: string, perms?: string[], role?: string | null): Access | undefined {
  if (area === 'self') return 'rw';
  if (perms) return can(perms, area, true) ? 'rw' : can(perms, area) ? 'r' : '-';
  return role && ROLE_KEYS.includes(role as RoleKey) ? accessOf(role as RoleKey, area) : undefined;
}

function RoleTable({ area, role }: { area: string; role?: string | null }) {
  return (
    <section>
      <h3 className="help-h3">چه کسی دسترسی دارد؟</h3>
      <p className="help-muted">
        حوزهٔ دسترسی این بخش: <b>{areaLabel(area)}</b>. جزئیات نقش‌ها در <span className="help-ui">تیم مدیریت</span>{' '}
        تعیین می‌شود.
      </p>
      <ul className="help-roles">
        {ROLE_KEYS.map((r) => {
          const a = accessOf(r, area);
          return (
            <li key={r} data-me={r === role || undefined}>
              <span>
                {ROLE_LABEL[r]}
                {r === role && <small> (شما)</small>}
              </span>
              <span className={`badge ${a === 'rw' ? 'b-ok' : a === 'r' ? 'b-in' : 'b-mu'}`}>{ACCESS_SYMBOL[a]}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function PartFold({ part, folds, idPrefix }: { part: HelpPart; folds: Folds; idPrefix: string }) {
  const open = folds.open.has(part.id);
  return (
    <div id={`${idPrefix}-${part.id}`} className="help-fold" data-open={open || undefined}>
      <h4>
        <button type="button" className="help-fold-head" aria-expanded={open} onClick={() => folds.toggle(part.id)}>
          <span className="help-fold-title">
            {part.title}
            <small>{plain(part.summary)}</small>
          </span>
        </button>
      </h4>
      {open && (
        <div className="help-fold-body help-prose">
          <Blocks blocks={part.blocks} />
          {part.tasks?.length ? <Tasks tasks={part.tasks} folds={folds} idPrefix={idPrefix} /> : null}
        </div>
      )}
    </div>
  );
}

function TopicView({ topic, target, perms, role, onOpenScreen, onNavigate, idPrefix }: ViewerProps & TopicProps) {
  const anchor = target.anchor ? registry.anchor(topic.slug, target.anchor) : undefined;
  const [view, setView] = useState(() => viewOf(anchor));
  const folds = useFolds(() => openFor(anchor));
  const top = useRef<HTMLElement>(null);
  const moved = useRef(false);

  // bring a deep-linked task, drawer or section into view once
  const jumpTo = anchor && anchor.kind !== 'tab' ? `${idPrefix}-${anchor.id}` : '';
  useEffect(() => {
    if (jumpTo) scrollTo(jumpTo);
  }, [jumpTo]);
  useEffect(() => {
    if (moved.current) top.current?.scrollIntoView?.({ block: 'nearest' });
  }, [view]);

  const show = (v: string) => {
    moved.current = true;
    setView(v);
  };
  const tabs = topic.tabs ?? [];
  const index = tabs.findIndex((t) => t.id === view);
  const tab = index >= 0 ? tabs[index] : undefined;
  const area = tab?.area ?? areaOfSection(topic.section);
  const mine = accessFor(area, perms, role);
  const Icon = registry.iconOf(topic.slug);

  return (
    <article ref={top} className="help-article" aria-label={`راهنمای ${topic.section}`}>
      <header className="help-head">
        {Icon && (
          <span className="help-tile">
            <Icon size={20} aria-hidden="true" />
          </span>
        )}
        <div>
          <h2>{topic.section}</h2>
          <p>
            <RichText text={topic.summary} />
          </p>
        </div>
      </header>

      <div className="help-actions">
        {mine && (
          <span className={`badge ${mine === 'rw' ? 'b-ok' : mine === 'r' ? 'b-in' : 'b-wn'}`}>
            دسترسی شما: {ACCESS_SYMBOL[mine]}
          </span>
        )}
        {mine !== '-' && onOpenScreen && (
          <button type="button" className="btn btn-g" onClick={() => onOpenScreen(topic.slug, tab?.id)}>
            <ExternalLink size={13} aria-hidden="true" />
            {tab ? `رفتن به تب «${tab.title}»` : 'رفتن به این صفحه'}
          </button>
        )}
      </div>

      {tabs.length > 0 && (
        <nav className="help-tabs" aria-label="تب‌های این راهنما">
          {[{ id: 'overview', title: 'نمای کلی' }, ...tabs].map((t) => (
            <button
              key={t.id}
              type="button"
              aria-current={view === t.id ? 'true' : undefined}
              onClick={() => show(t.id)}
            >
              {t.title}
            </button>
          ))}
        </nav>
      )}

      {tab ? (
        <div className="help-prose" id={`${idPrefix}-${tab.id}`}>
          <p className="help-lead">
            <RichText text={tab.summary} />
          </p>
          <Blocks blocks={tab.blocks} />
          {tab.tasks?.length ? (
            <section>
              <h3 className="help-h3">کارهای این تب</h3>
              <Tasks tasks={tab.tasks} folds={folds} idPrefix={idPrefix} />
            </section>
          ) : null}
          <div className="help-pager">
            {index > 0 ? (
              <button type="button" className="btn btn-g" onClick={() => show(tabs[index - 1].id)}>
                تب قبلی: {tabs[index - 1].title}
              </button>
            ) : (
              <span />
            )}
            {index < tabs.length - 1 && (
              <button type="button" className="btn btn-g" onClick={() => show(tabs[index + 1].id)}>
                تب بعدی: {tabs[index + 1].title}
                <ArrowLeft size={13} aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="help-prose">
          <section id={`${idPrefix}-intro`}>
            <Blocks blocks={topic.intro} />
          </section>
          {tabs.length > 0 && (
            <section>
              <h3 className="help-h3">تب‌های این صفحه</h3>
              <div className="help-tabcards">
                {tabs.map((t) => (
                  <button key={t.id} type="button" onClick={() => show(t.id)}>
                    <b>{t.title}</b>
                    <small>{plain(t.summary)}</small>
                  </button>
                ))}
              </div>
            </section>
          )}
          <section id={`${idPrefix}-common-tasks`}>
            <h3 className="help-h3">{SECTION_TITLE['common-tasks']}</h3>
            <Tasks tasks={topic.tasks} folds={folds} idPrefix={idPrefix} />
          </section>
          {topic.parts?.length ? (
            <section>
              <h3 className="help-h3">بخش‌ها، پنجره‌ها و فرم‌ها</h3>
              <div className="help-stack">
                {topic.parts.map((p) => (
                  <PartFold key={p.id} part={p} folds={folds} idPrefix={idPrefix} />
                ))}
              </div>
            </section>
          ) : null}
          {topic.faq?.length ? (
            <section id={`${idPrefix}-faq`}>
              <h3 className="help-h3">{SECTION_TITLE.faq}</h3>
              <Faq items={topic.faq} />
            </section>
          ) : null}
          {topic.pitfalls?.length ? (
            <section id={`${idPrefix}-pitfalls`}>
              <h3 className="help-h3">{SECTION_TITLE.pitfalls}</h3>
              <ul className="help-pitfalls">
                {topic.pitfalls.map((p, i) => (
                  <li key={i}>
                    <TriangleAlert size={14} aria-hidden="true" />
                    <span>
                      <RichText text={p} />
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          <RoleTable area={area} role={role} />
          <Related slugs={topic.related} onNavigate={onNavigate} />
        </div>
      )}
    </article>
  );
}
interface TopicProps {
  topic: HelpTopic;
  target: HelpTarget;
}

function GuideView({ guide, target, onNavigate, idPrefix }: ViewerProps & { guide: HelpGuide; target: HelpTarget }) {
  const anchor = target.anchor ? registry.anchor(guide.slug, target.anchor) : undefined;
  const folds = useFolds(() => openFor(anchor));
  const jumpTo = anchor ? `${idPrefix}-${anchor.id}` : '';
  useEffect(() => {
    if (jumpTo) scrollTo(jumpTo);
  }, [jumpTo]);
  const Icon = guideIcon(guide.icon);
  return (
    <article className="help-article" aria-label={guide.title}>
      <header className="help-head">
        <span className="help-tile">
          <Icon size={20} aria-hidden="true" />
        </span>
        <div>
          <h2>{guide.title}</h2>
          <p>
            <RichText text={guide.summary} />
          </p>
        </div>
      </header>
      <div className="help-prose">
        <Blocks blocks={guide.blocks} />
        {guide.tasks?.length ? (
          <section>
            <h3 className="help-h3">{SECTION_TITLE['common-tasks']}</h3>
            <Tasks tasks={guide.tasks} folds={folds} idPrefix={idPrefix} />
          </section>
        ) : null}
        <Related slugs={guide.related} onNavigate={onNavigate} />
      </div>
    </article>
  );
}

export function GlossaryView({
  target,
  onNavigate,
  idPrefix,
}: Pick<ViewerProps, 'onNavigate' | 'idPrefix'> & { target: HelpTarget }) {
  const [q, setQ] = useState('');
  const folded = normalizeFa(q);
  const terms = registry.glossary.filter(
    (t) => !folded || normalizeFa(`${t.term} ${t.en ?? ''} ${plain(t.def)}`).includes(folded),
  );
  const jumpTo = target.anchor ? registry.glossary.findIndex((t) => t.term === target.anchor) : -1;
  useEffect(() => {
    if (jumpTo >= 0) scrollTo(`${idPrefix}-term-${jumpTo}`);
  }, [jumpTo, idPrefix]);
  return (
    <article className="help-article" aria-label="واژه‌نامه">
      <header className="help-head">
        <div>
          <h2>واژه‌نامه</h2>
          <p>معنی اصطلاح‌هایی که در پنل می‌بینید.</p>
        </div>
      </header>
      <label className="help-searchbox">
        <Search size={15} aria-hidden="true" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="فیلتر واژه‌ها…"
          aria-label="فیلتر واژه‌ها"
        />
      </label>
      <dl className="help-glossary">
        {terms.map((t) => {
          const i = registry.glossary.indexOf(t);
          return (
            <div key={t.term} id={`${idPrefix}-term-${i}`} data-hit={i === jumpTo || undefined}>
              <dt>
                {t.term}
                {t.en && <bdi dir="ltr">{t.en}</bdi>}
              </dt>
              <dd>
                <RichText text={t.def} />
                {t.see?.length ? (
                  <span className="help-chips">
                    {t.see.map((slug) => (
                      <button key={slug} type="button" className="help-chip" onClick={() => onNavigate({ slug })}>
                        {registry.titleOf(slug)}
                      </button>
                    ))}
                  </span>
                ) : null}
              </dd>
            </div>
          );
        })}
      </dl>
      {!terms.length && <p className="help-muted">واژه‌ای پیدا نشد.</p>}
    </article>
  );
}

export function HelpTopicView(props: ViewerProps & { target: HelpTarget }) {
  const { target } = props;
  if (target.slug === 'glossary') return <GlossaryView {...props} />;
  const entity = registry.entity(target.slug);
  if (!entity)
    return (
      <div className="help-empty" role="status">
        <p>برای این صفحه هنوز راهنمایی نوشته نشده است.</p>
        <p className="help-muted">از جستجوی بالا یا «مرکز راهنما» استفاده کنید.</p>
      </div>
    );
  return entity.kind === 'topic' ? (
    <TopicView {...props} topic={entity.topic} />
  ) : (
    <GuideView {...props} guide={entity.guide} />
  );
}
