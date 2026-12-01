// «مرکز راهنما» (#/help): everything in one place — search, getting-started guides, the help of every screen grouped like the
// menu, a «I want to …» list of all procedures, and the glossary. `#/help?topic=<slug>&anchor=<id>` opens one article.
import { useEffect, useState } from 'react';
import { ArrowLeft, ArrowRight, BookA, ChevronDown, ChevronLeft, Lock } from 'lucide-react';
import { groups } from '../app/adminNav.ts';
import { parseHash } from './context.ts';
import { faNum } from './blocks.tsx';
import { useHelpState } from './helpStore.ts';
import type { HelpTarget } from './helpStore.ts';
import { HelpSearch } from './HelpSearch.tsx';
import { accessFor, HelpTopicView } from './HelpTopicView.tsx';
import { guideIcon } from './icons.ts';
import { openScreen } from './openScreen.ts';
import { HelpNavContext, plain } from './RichText.tsx';
import { helpHref, registry } from './registry.ts';
import { areaOfSection } from './roles.ts';
import type { HelpTopic } from './types.ts';
import './help.css';

const go = (t?: HelpTarget) => {
  window.location.hash = helpHref(t?.slug, t?.anchor).slice(1);
};

interface Props {
  perms?: string[];
  role?: string | null;
}

const tasksOf = (t: HelpTopic) => [
  ...t.tasks.map((task) => ({ task, where: '' })),
  ...[...(t.tabs ?? []), ...(t.parts ?? [])].flatMap((p) => (p.tasks ?? []).map((task) => ({ task, where: p.title }))),
];

function Home({ perms, role }: Props) {
  const [query, setQuery] = useState('');
  const total = registry.topics.reduce((n, t) => n + tasksOf(t).length, 0);
  return (
    <div className="help-page space-y-8">
      <section className="help-hero">
        <h2>چطور می‌توانیم کمک کنیم؟</h2>
        <p>
          راهنمای {faNum(registry.topics.length)} بخش پنل و {faNum(total)} کار گام‌به‌گام. در هر صفحه هم با کلید{' '}
          <kbd dir="ltr">F1</kbd> راهنمای همان‌جا باز می‌شود.
        </p>
        <HelpSearch large query={query} onQuery={setQuery} onPick={go} />
      </section>

      {!query.trim() && (
        <>
          {registry.guides.length > 0 && (
            <section aria-labelledby="help-guides">
              <h3 id="help-guides" className="help-h2">
                از اینجا شروع کنید
              </h3>
              <div className="help-grid">
                {registry.guides.map((g) => {
                  const Icon = guideIcon(g.icon);
                  return (
                    <a key={g.slug} className="help-card" href={helpHref(g.slug)}>
                      <span className="help-tile">
                        <Icon size={19} aria-hidden="true" />
                      </span>
                      <b>{g.title}</b>
                      <small>{plain(g.summary)}</small>
                    </a>
                  );
                })}
                {registry.glossary.length > 0 && (
                  <a className="help-card" href={helpHref('glossary')}>
                    <span className="help-tile">
                      <BookA size={19} aria-hidden="true" />
                    </span>
                    <b>واژه‌نامه</b>
                    <small>معنی {faNum(registry.glossary.length)} اصطلاحی که در پنل می‌بینید.</small>
                  </a>
                )}
              </div>
            </section>
          )}

          <section aria-labelledby="help-sections">
            <h3 id="help-sections" className="help-h2">
              راهنمای بخش‌های پنل
            </h3>
            {groups.map(([group, items]) => {
              const topics = items.map(([, , slug]) => registry.topic(slug)).filter((t): t is HelpTopic => !!t);
              if (!topics.length) return null;
              return (
                <div key={group} className="mb-5">
                  <h4 className="help-group">{group}</h4>
                  <div className="help-grid">
                    {topics.map((t) => {
                      const Icon = registry.iconOf(t.slug);
                      const locked = accessFor(areaOfSection(t.section), perms, role) === '-';
                      return (
                        <a key={t.slug} className="help-card" data-locked={locked || undefined} href={helpHref(t.slug)}>
                          <span className="help-tile">{Icon && <Icon size={19} aria-hidden="true" />}</span>
                          <b>{t.section}</b>
                          <small>{plain(t.summary)}</small>
                          <em>
                            {t.tabs?.length ? `${faNum(t.tabs.length)} تب · ` : ''}
                            {faNum(tasksOf(t).length)} کار
                            {locked && (
                              <span>
                                <Lock size={11} aria-hidden="true" /> نقش شما دسترسی ندارد
                              </span>
                            )}
                          </em>
                        </a>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </section>

          <section aria-labelledby="help-howto">
            <h3 id="help-howto" className="help-h2">
              می‌خواهم…
            </h3>
            <p className="help-muted mb-3">فهرست همهٔ کارها؛ بخش را باز کنید و کار مورد نظر را انتخاب کنید.</p>
            <div className="help-howto">
              {registry.topics.map((t) => (
                <details key={t.slug} className="help-fold">
                  <summary>
                    <ChevronDown size={15} aria-hidden="true" />
                    <span>{t.section}</span>
                    <small>{faNum(tasksOf(t).length)} کار</small>
                  </summary>
                  <ul className="help-fold-body">
                    {tasksOf(t).map(({ task, where }) => (
                      <li key={task.id}>
                        <a href={helpHref(t.slug, task.id)}>
                          <span>{plain(task.title)}</span>
                          {where && <small>{where}</small>}
                        </a>
                      </li>
                    ))}
                  </ul>
                </details>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function Article({ target, perms, role }: Props & { target: HelpTarget }) {
  const [query, setQuery] = useState('');
  const entity = registry.entity(target.slug);
  const title = target.slug === 'glossary' ? 'واژه‌نامه' : (registry.titleOf(target.slug) ?? 'راهنما');
  const group = registry.groupOf(target.slug) ?? (entity?.kind === 'guide' ? 'آموزش‌ها' : undefined);
  const index = registry.topics.findIndex((t) => t.slug === target.slug);
  const prev = index > 0 ? registry.topics[index - 1] : undefined;
  const next = index >= 0 ? registry.topics[index + 1] : undefined;
  const anchors = entity ? registry.anchors(target.slug) : [];
  useEffect(() => {
    if (!target.anchor) window.scrollTo?.(0, 0);
  }, [target.slug, target.anchor]);

  return (
    <div className="help-page space-y-4">
      <div className="help-top">
        <nav aria-label="مسیر" className="help-crumbs">
          <a href={helpHref()}>مرکز راهنما</a>
          {group && (
            <>
              <ChevronLeft size={13} aria-hidden="true" />
              <span>{group}</span>
            </>
          )}
          <ChevronLeft size={13} aria-hidden="true" />
          <b aria-current="page">{title}</b>
        </nav>
        <HelpSearch query={query} onQuery={setQuery} onPick={go} />
      </div>
      <div className="help-columns" hidden={query.trim().length > 0}>
        <div className="card help-main">
          <HelpNavContext.Provider value={go}>
            <HelpTopicView
              key={`${target.slug}#${target.anchor ?? ''}`}
              idPrefix="help-page"
              target={target}
              perms={perms}
              role={role}
              onNavigate={go}
              onOpenScreen={(slug, tab) => void openScreen(slug, tab)}
            />
          </HelpNavContext.Provider>
        </div>
        {anchors.length > 0 && (
          <nav className="help-toc card" aria-label="در این راهنما">
            <b>در این راهنما</b>
            <ul>
              {anchors.map((a) => (
                <li key={a.id} data-depth={a.kind === 'task' ? 1 : 0}>
                  <a href={helpHref(target.slug, a.id)} aria-current={a.id === target.anchor ? 'true' : undefined}>
                    {plain(a.title)}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </div>
      {(prev || next) && !query.trim() && (
        <div className="help-pager">
          {prev ? (
            <a className="btn btn-g" href={helpHref(prev.slug)}>
              <ArrowRight size={13} aria-hidden="true" />
              {prev.section}
            </a>
          ) : (
            <span />
          )}
          {next && (
            <a className="btn btn-g" href={helpHref(next.slug)}>
              {next.section}
              <ArrowLeft size={13} aria-hidden="true" />
            </a>
          )}
        </div>
      )}
    </div>
  );
}

export default function HelpCenter({ perms, role }: Props) {
  const { params } = parseHash(useHelpState().location);
  const slug = params.get('topic');
  return slug ? (
    <Article target={{ slug, anchor: params.get('anchor') ?? undefined }} perms={perms} role={role} />
  ) : (
    <Home perms={perms} role={role} />
  );
}
