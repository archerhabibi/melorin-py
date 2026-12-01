import { useState } from 'react';
import { Activity } from 'lucide-react';
import { Drawer } from '../../shared/kit.tsx';
import PanelNodesTab from './PanelNodesTab.tsx';
import PanelConsoleTab from './PanelConsoleTab.tsx';
import PanelEventsTab from './PanelEventsTab.tsx';
import PanelCapacityTab from './PanelCapacityTab.tsx';
import PanelTemplatesTab from './PanelTemplatesTab.tsx';
import PanelPhase5Tab from './PanelPhase5Tab.tsx';
import PanelAccessTab from './PanelAccessTab.tsx';
import type { Toast } from '../../shared/types.ts';

export const DETAIL_TABS: [string, string][] = [
  ['nodes', 'نودها'],
  ['console', 'کنسول و اشتراک'],
  ['events', 'رویدادهای زنده'],
  ['capacity', 'ظرفیت و فروش'],
  ['templates', 'تمپلیت‌ها'],
  ['observe', 'شاخص و پشتیبان'],
  ['access', 'دسترسی'],
];

const detailTab = (id?: string | null) => (DETAIL_TABS.some(([k]) => k === id) ? (id as string) : 'nodes');

/** The panel-scoped tabs. ``panelId`` may be empty: each tab then shows its own "choose a panel" state. */
export function PanelDetailTabs({
  api,
  toast,
  panelId,
  panelName,
  tab: first,
  onTabChange,
}: {
  panelName?: string;
  api: { base: string };
  toast: Toast;
  panelId?: string;
  tab?: string | null;
  onTabChange?: (tab: string) => void;
}) {
  const [tab, setTab] = useState(() => detailTab(first));
  return (
    <>
      <div className="flex flex-wrap gap-2 pb-3">
        {DETAIL_TABS.map(([key, text]) => (
          <button
            key={key}
            className={`btn ${tab === key ? '' : 'btn-g'}`}
            onClick={() => {
              setTab(key);
              onTabChange?.(key);
            }}
          >
            {text}
          </button>
        ))}
      </div>
      {tab === 'nodes' && <PanelNodesTab api={api} panelId={panelId} toast={toast} />}
      {tab === 'console' && <PanelConsoleTab api={api} panelId={panelId} toast={toast} />}
      {tab === 'events' && <PanelEventsTab api={api} panelId={panelId} toast={toast} />}
      {tab === 'capacity' && <PanelCapacityTab api={api} panelId={panelId} toast={toast} />}
      {tab === 'templates' && <PanelTemplatesTab api={api} panelId={panelId} toast={toast} />}
      {tab === 'observe' && <PanelPhase5Tab api={api} panelId={panelId} toast={toast} />}
      {tab === 'access' && <PanelAccessTab api={api} panelId={panelId} panelName={panelName} toast={toast} />}
    </>
  );
}

/** Everything an admin does TO one panel, as tabs of that panel (was the panel-ops screen with a panel selector). */
export function PanelDetailDrawer({
  api,
  toast,
  panel,
  tab,
  onClose,
}: {
  api: { base: string };
  toast: Toast;
  panel: { id: string; name: string };
  tab?: string | null;
  onClose: () => void;
}) {
  // the help of the drawer follows its active tab (help topic «panels», part ops-<tab>)
  const [active, setActive] = useState(() => detailTab(tab));
  return (
    <Drawer
      help={{ slug: 'panels', anchor: `ops-${active}` }}
      title={panel.name}
      subtitle="عملیات پنل"
      icon={<Activity size={18} />}
      onClose={onClose}
    >
      <PanelDetailTabs
        api={api}
        toast={toast}
        panelId={panel.id}
        panelName={panel.name}
        tab={tab}
        onTabChange={setActive}
      />
    </Drawer>
  );
}
