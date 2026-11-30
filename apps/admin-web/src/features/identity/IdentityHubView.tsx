// «هویت» — one screen for customer identity (docs/21), three tabs (Google/Telegram sign-in settings moved to Settings, owner-only):
//   review  «نیاز به بررسی»      conflicts Core could not settle: an admin decides (IdentityReviewsView)
//   auto    «انجام‌شده خودکار»   accounts Core folded together by itself (read-only report)
//   devices «دستگاه‌های مورداعتماد» browsers that sign visitors in without a manual step; trust can be revoked
import { replaceHash } from '../../shared/location.ts';
import { SCREEN_TABS } from '../../app/screenTabs.ts';
import { HelpButton } from '../../help/HelpButton.tsx';
import { lazy, Suspense, useEffect, useState } from 'react';
import { typedClient } from '../../api/api.ts';
import { Segmented, num } from '../../shared/kit.tsx';
import type { Json, Toast } from '../../shared/types.ts';

const IdentityReviewsView = lazy(() => import('./IdentityReviewsView.tsx'));
const IdentityAutoView = lazy(() => import('./IdentityAutoView.tsx'));

const TABS: readonly string[] = SCREEN_TABS.identity;
const tabFromHash = () => {
  const q = typeof window === 'undefined' ? '' : window.location.hash.split('?')[1] || '';
  const t = new URLSearchParams(q).get('tab');
  return TABS.includes(t ?? '') ? t : 'review';
};

export default function IdentityHubView({ api, toast }: { api?: Json; toast: Toast }) {
  const [tab, setTab] = useState(tabFromHash);
  const [open, setOpen] = useState<Json>(null); // number of conflicts waiting for a decision (badge on the first tab)
  useEffect(() => {
    let alive = true;
    typedClient(api.base)
      .get('/api/v1/admin/identity-link-reviews', { params: { query: { status: 'open' } } })
      .then((r) => (r.data as Json[] | undefined) ?? [])
      .then((rows) => alive && setOpen(rows.filter((x: Json) => !x.auto).length))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [api.base, tab]);
  const pick = (v: Json) => {
    setTab(v);
    // deep link: #/identity?tab=auto (switching tabs adds no history entry)
    replaceHash(`#/identity${v === 'review' ? '' : `?tab=${v}`}`);
  };
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label="بخش هویت"
          value={tab}
          onChange={pick}
          options={[
            ['review', <>نیاز به بررسی {open > 0 && <b className="num">{num(open)}</b>}</>],
            ['auto', 'انجام‌شده خودکار'],
            ['devices', 'دستگاه‌های مورداعتماد'],
          ]}
        />
        <HelpButton label="راهنمای این تب" />
      </div>
      <Suspense fallback={<div className="skel h-44" />}>
        {tab === 'review' && <IdentityReviewsView api={api} toast={toast} />}
        {tab === 'auto' && <IdentityAutoView key="merges" api={api} toast={toast} section="merges" />}
        {tab === 'devices' && <IdentityAutoView key="devices" api={api} toast={toast} section="devices" />}
      </Suspense>
    </div>
  );
}
