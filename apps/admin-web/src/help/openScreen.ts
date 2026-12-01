// «برو به این صفحه» from a help topic.
import { confirmDialog } from '../shared/ui.tsx';

/** The shell remounts the current screen on this event (its tab is read when it mounts). */
export const REMOUNT_EVENT = 'melorin:remount-screen';

/** Navigate to a screen (and tab). Asks first when an open drawer or dialog would be thrown away. */
export async function openScreen(slug: string, tab?: string): Promise<boolean> {
  const overlay = document.querySelector('[role="dialog"][aria-modal="true"]:not([data-help-panel])');
  if (
    overlay &&
    !(await confirmDialog('پنجرهٔ باز بسته می‌شود و تغییرات ذخیره‌نشدهٔ آن از بین می‌رود. ادامه می‌دهید؟', {
      title: 'رفتن به صفحه',
      ok: 'بله، برو',
    }))
  )
    return false;
  const same = window.location.hash.split('?')[0] === `#/${slug}`;
  window.location.hash = `/${slug}${tab ? `?tab=${tab}` : ''}`;
  if (same) window.dispatchEvent(new Event(REMOUNT_EVENT));
  return true;
}
