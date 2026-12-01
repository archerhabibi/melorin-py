// The renderer of every content block (types.ts) and of the step-by-step task cards.
import { useState } from 'react';
import { Check, ChevronDown, ChevronLeft, Info, Lightbulb, ShieldAlert, TriangleAlert } from 'lucide-react';
import { plain, RichText } from './RichText.tsx';
import type { HelpBlock, HelpTask, HelpTone } from './types.ts';

export const faNum = (n: number) => n.toLocaleString('fa-IR');

const TONE = {
  tip: { Icon: Lightbulb, label: 'پیشنهاد' },
  info: { Icon: Info, label: 'بدانید' },
  warn: { Icon: TriangleAlert, label: 'مراقب باشید' },
  danger: { Icon: ShieldAlert, label: 'هشدار مهم' },
} satisfies Record<HelpTone, { Icon: typeof Info; label: string }>;

const Title = ({ text }: { text?: string }) =>
  text ? (
    <h4 className="help-h4">
      <RichText text={text} />
    </h4>
  ) : null;

export function Block({ block }: { block: HelpBlock }) {
  switch (block.kind) {
    case 'p':
      return (
        <p>
          <RichText text={block.text} />
        </p>
      );
    case 'steps':
    case 'list': {
      const List = block.kind === 'steps' ? 'ol' : 'ul';
      return (
        <div>
          <Title text={block.title} />
          <List className={block.kind === 'steps' ? 'help-numbered' : 'help-list'}>
            {block.items.map((item, i) => (
              <li key={i}>
                <RichText text={item} />
              </li>
            ))}
          </List>
        </div>
      );
    }
    case 'note': {
      const { Icon, label } = TONE[block.tone];
      return (
        <div role="note" className={`help-note help-note-${block.tone}`}>
          <Icon size={17} aria-hidden="true" />
          <div>
            <b>{block.title ? <RichText text={block.title} /> : label}</b>
            <p>
              <RichText text={block.text} />
            </p>
          </div>
        </div>
      );
    }
    case 'fields':
      return (
        <div>
          <Title text={block.title} />
          <dl className="help-fields">
            {block.items.map((f, i) => (
              <div key={i}>
                <dt>
                  <RichText text={f.name} />
                </dt>
                <dd>
                  <RichText text={f.desc} />
                  {f.example && (
                    <span className="help-example">
                      نمونه: <bdi>{f.example}</bdi>
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      );
    case 'statuses':
      return (
        <div>
          <Title text={block.title} />
          <ul className="help-statuses">
            {block.items.map((s, i) => (
              <li key={i}>
                <span className={`badge b-${s.tone ?? 'mu'}`}>
                  <RichText text={s.name} />
                </span>
                <span>
                  <RichText text={s.desc} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      );
    case 'flow':
      return (
        <div>
          <Title text={block.title} />
          <ol className="help-flow">
            {block.items.map((stage, i) => (
              <li key={i}>
                {i > 0 && <ChevronLeft size={14} aria-hidden="true" />}
                <span>
                  <RichText text={stage} />
                </span>
              </li>
            ))}
          </ol>
        </div>
      );
    case 'table':
      return (
        <div>
          <Title text={block.title} />
          {/* a wide table scrolls inside its own box; the box is focusable so the keyboard can scroll it */}
          {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
          <div className="help-table-wrap" tabIndex={0} role="region" aria-label={plain(block.title ?? 'جدول')}>
            <table className="help-table">
              <thead>
                <tr>
                  {block.head.map((h, i) => (
                    <th key={i} scope="col">
                      <RichText text={h} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((cell, j) =>
                      j === 0 ? (
                        <th key={j} scope="row">
                          <RichText text={cell} />
                        </th>
                      ) : (
                        <td key={j}>
                          <RichText text={cell} />
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      );
    case 'faq':
      return (
        <div>
          <Title text={block.title} />
          <Faq items={block.items} />
        </div>
      );
  }
}

export const Blocks = ({ blocks }: { blocks: HelpBlock[] }) => (
  <>
    {blocks.map((b, i) => (
      <Block key={i} block={b} />
    ))}
  </>
);

export const Faq = ({ items }: { items: { q: string; a: string }[] }) => (
  <div className="help-stack">
    {items.map((f, i) => (
      <details key={i} className="help-fold">
        <summary>
          <ChevronDown size={15} aria-hidden="true" />
          <span>{plain(f.q)}</span>
        </summary>
        <div className="help-fold-body">
          <p>
            <RichText text={f.a} />
          </p>
        </div>
      </details>
    ))}
  </div>
);

/** «چطور …؟»: a collapsible procedure. Each step number can be ticked off while following along. */
export function TaskCard({
  task,
  open,
  onToggle,
  domId,
}: {
  task: HelpTask;
  open: boolean;
  onToggle: () => void;
  domId: string;
}) {
  const [done, setDone] = useState<number[]>([]);
  const toggle = (i: number) => setDone((d) => (d.includes(i) ? d.filter((x) => x !== i) : [...d, i]));
  return (
    <div id={domId} className="help-fold" data-open={open || undefined}>
      <h4>
        <button type="button" className="help-fold-head" aria-expanded={open} onClick={onToggle}>
          <ChevronDown size={15} aria-hidden="true" />
          <span>{plain(task.title)}</span>
          <small>{faNum(task.steps.length)} گام</small>
        </button>
      </h4>
      {open && (
        <div className="help-fold-body">
          <ol className="help-steps">
            {task.steps.map((step, i) => (
              <li key={i} data-done={done.includes(i) || undefined}>
                <button
                  type="button"
                  className="help-stepn"
                  aria-pressed={done.includes(i)}
                  aria-label={`گام ${faNum(i + 1)} انجام شد`}
                  title="با کلیک، این گام را انجام‌شده علامت بزنید"
                  onClick={() => toggle(i)}
                >
                  {done.includes(i) ? <Check size={13} aria-hidden="true" /> : faNum(i + 1)}
                </button>
                <span>
                  <RichText text={step} />
                </span>
              </li>
            ))}
          </ol>
          {task.note && (
            <p className="help-tasknote">
              <RichText text={task.note} />
            </p>
          )}
          {done.length === task.steps.length && (
            <p role="status" className="help-alldone">
              <Check size={14} aria-hidden="true" /> همهٔ گام‌ها انجام شد.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
