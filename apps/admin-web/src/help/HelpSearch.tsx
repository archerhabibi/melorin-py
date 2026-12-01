// The search box of the panel and of the Help Center page, with keyboard-navigable results.
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import { KIND_LABEL, normalizeFa, searchHelpNear, targetOf } from './search.ts';
import type { SearchHit } from './search.ts';
import type { HelpTarget } from './helpStore.ts';

function Marked({ text, words }: { text: string; words: string[] }) {
  return (
    <>
      {text.split(/(\s+)/).map((part, i) => {
        const n = normalizeFa(part);
        return n && words.some((w) => n.startsWith(w)) ? <mark key={i}>{part}</mark> : part;
      })}
    </>
  );
}

export function HelpSearch({
  query,
  onQuery,
  onPick,
  placeholder = 'جستجو در راهنما… مثلاً «تأیید رسید»',
  large = false,
}: {
  query: string;
  onQuery: (q: string) => void;
  onPick: (target: HelpTarget) => void;
  placeholder?: string;
  large?: boolean;
}) {
  const active = query.trim().length > 0;
  const hits = useMemo(() => (active ? searchHelpNear(query) : []), [query, active]);
  const nearCount = hits.filter((h) => h.near).length;
  const words = useMemo(() => normalizeFa(query).split(' ').filter(Boolean), [query]);
  const [at, setAt] = useState(0);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();
  useEffect(() => setAt(0), [query]);
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' });
  }, [at]);

  const pick = (hit: SearchHit) => {
    onQuery('');
    onPick(targetOf(hit));
  };

  return (
    <div className="help-search">
      <div className={`help-searchbox ${large ? 'help-searchbox-lg' : ''}`}>
        <Search size={large ? 19 : 15} aria-hidden="true" />
        <input
          type="text"
          role="combobox"
          aria-expanded={active}
          aria-controls={`${id}-list`}
          aria-activedescendant={hits[at] ? `${id}-${at}` : undefined}
          aria-label="جستجو در راهنما"
          autoComplete="off"
          value={query}
          placeholder={placeholder}
          onChange={(e) => onQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault();
              setAt((i) => Math.min(i + 1, hits.length - 1));
            } else if (e.key === 'ArrowUp') {
              e.preventDefault();
              setAt((i) => Math.max(i - 1, 0));
            } else if (e.key === 'Enter' && hits[at]) {
              e.preventDefault();
              pick(hits[at]);
            } else if (e.key === 'Escape' && query) {
              // the first Escape only clears the search; the panel stays open
              e.preventDefault();
              e.stopPropagation();
              onQuery('');
            }
          }}
        />
        {query && (
          <button type="button" aria-label="پاک‌کردن جستجو" onClick={() => onQuery('')}>
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </div>
      {active && (
        <>
          <p role="status" className="help-muted help-count">
            {!hits.length
              ? 'چیزی پیدا نشد. واژهٔ ساده‌تری بنویسید.'
              : nearCount === hits.length
                ? `نتیجهٔ دقیقی برای همهٔ واژه‌ها نبود؛ ${hits.length.toLocaleString('fa-IR')} مورد نزدیک پیدا شد.`
                : nearCount
                  ? `${(hits.length - nearCount).toLocaleString('fa-IR')} نتیجه؛ ${nearCount.toLocaleString('fa-IR')} مورد آخر فقط با بخشی از واژه‌ها مطابقت دارد.`
                  : `${hits.length.toLocaleString('fa-IR')} نتیجه`}
          </p>
          <ul ref={list} id={`${id}-list`} role="listbox" aria-label="نتیجه‌های جستجو" className="help-results">
            {hits.map((hit, i) => (
              <li
                key={`${hit.entry.kind}-${hit.entry.slug}-${hit.entry.anchor ?? hit.entry.term ?? ''}-${i}`}
                role="none"
              >
                <button
                  type="button"
                  id={`${id}-${i}`}
                  role="option"
                  aria-selected={i === at}
                  tabIndex={-1}
                  onMouseEnter={() => setAt(i)}
                  onClick={() => pick(hit)}
                >
                  <span className="help-kind">{KIND_LABEL[hit.entry.kind]}</span>
                  <b>
                    <Marked text={hit.entry.title} words={words} />
                  </b>
                  <small className="help-crumb">
                    {hit.entry.crumb}
                    {hit.near ? ' · مطابقت جزئی' : ''}
                  </small>
                  {hit.snippet && (
                    <small>
                      <Marked text={hit.snippet} words={words} />
                    </small>
                  )}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
