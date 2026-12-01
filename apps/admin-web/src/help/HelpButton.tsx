// The in-page «راهنما» button. Without a target it opens the help of what the admin is looking at and keeps following it.
import { CircleHelp } from 'lucide-react';
import { openHelp } from './helpStore.ts';
import type { HelpTarget } from './helpStore.ts';

export function HelpButton({
  target,
  label = 'راهنما',
  iconOnly = false,
  className = '',
}: {
  target?: HelpTarget;
  label?: string;
  iconOnly?: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      className={`btn btn-g ${iconOnly ? '!px-2' : ''} ${className}`}
      aria-label={label}
      title={`${label} (F1)`}
      aria-haspopup="dialog"
      onClick={() => openHelp(target ?? null)}
    >
      <CircleHelp size={15} aria-hidden="true" />
      {!iconOnly && label}
    </button>
  );
}
