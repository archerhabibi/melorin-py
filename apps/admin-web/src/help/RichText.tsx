// Renders the inline markup of help text (inline.ts). A [[link]] asks whoever shows the text (panel or page) to go there.
import { createContext, Fragment, useContext } from 'react';
import { parseInline, plainText } from './inline.ts';
import type { InlineToken } from './inline.ts';
import { registry } from './registry.ts';
import { openHelp } from './helpStore.ts';
import type { HelpTarget } from './helpStore.ts';

export const HelpNavContext = createContext<(target: HelpTarget) => void>(openHelp);

/** A “label” up to this long stays on one line (about 180px at the help's font size); a longer one may wrap. */
const SHORT_LABEL = 24;

const spell = (slug: string, anchor?: string) => registry.titleOf(slug, anchor);
/** The text without markup, for places that cannot hold elements (button labels, aria). */
export const plain = (text: string) => plainText(text, spell);

function Tokens({ tokens }: { tokens: InlineToken[] }) {
  const go = useContext(HelpNavContext);
  return (
    <>
      {tokens.map((t, i) => {
        switch (t.t) {
          case 'text':
            return <Fragment key={i}>{t.v}</Fragment>;
          case 'b':
            return (
              <strong key={i}>
                <Tokens tokens={t.v} />
              </strong>
            );
          case 'code':
            return (
              <code key={i} dir="ltr" className="help-code">
                {t.v}
              </code>
            );
          case 'ui':
            return (
              <span key={i} className={t.v.length <= SHORT_LABEL ? 'help-ui help-ui-short' : 'help-ui'}>
                {t.v}
              </span>
            );
          case 'link':
            return (
              <button
                key={i}
                type="button"
                className="help-link"
                onClick={() => go({ slug: t.slug, anchor: t.anchor })}
              >
                {t.label ?? spell(t.slug, t.anchor) ?? t.slug}
              </button>
            );
        }
      })}
    </>
  );
}

export const RichText = ({ text }: { text: string }) => <Tokens tokens={parseInline(text)} />;
