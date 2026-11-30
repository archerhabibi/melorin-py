// F1 anywhere, or «?» (Persian layout: «؟») outside a text field, opens and closes the help of what is on screen.
import { useEffect } from 'react';
import { toggleHelp } from './helpStore.ts';

const isTyping = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));

export function useHelpKeys() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const question = (e.key === '?' || e.key === '؟') && !e.ctrlKey && !e.metaKey && !e.altKey && !isTyping(e.target);
      if (e.key !== 'F1' && !question) return;
      e.preventDefault();
      toggleHelp();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
}
