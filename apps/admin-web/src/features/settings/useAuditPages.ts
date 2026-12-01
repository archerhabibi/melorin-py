// Audit log loader: first page newest-first, then older pages on demand.
// Data: GET /api/v1/admin/audit?limit&offset -> { total, items }; `total` counts the whole log, not the loaded part.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useAlive } from '../../shared/kit.tsx';

export const AUDIT_PAGE = 500;

export type AuditEvent = {
  id: string;
  actor_id: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  store_id: string | null;
  data: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
};

type Call = (path: string) => Promise<Response>;
type Page = { items: AuditEvent[]; total: number };

async function fetchPage(call: Call, offset: number): Promise<Page> {
  const r = await call(`/api/v1/admin/audit?limit=${AUDIT_PAGE}&offset=${offset}`);
  if (!r.ok) throw new Error('audit');
  const d = await r.json();
  const items: AuditEvent[] = Array.isArray(d) ? d : d.items || [];
  return { items, total: Number(Array.isArray(d) ? items.length : (d.total ?? items.length)) };
}

export function useAuditPages(call: Call) {
  const [rows, setRows] = useState<AuditEvent[] | null>(null);
  const [total, setTotal] = useState(0);
  const [failed, setFailed] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const alive = useAlive();
  // Loaded rows, read when the next page is requested; a ref keeps `loadMore` stable and race-free.
  const have = useRef<AuditEvent[]>([]);
  const busy = useRef(false);

  const load = useCallback(async () => {
    try {
      const p = await fetchPage(call, 0);
      if (!alive.current) return;
      have.current = p.items;
      setRows(p.items);
      setTotal(p.total);
      setFailed(false);
    } catch {
      if (!alive.current) return;
      setFailed(true);
      setRows((x) => x || []);
    }
  }, [call]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    load();
  }, [load]);

  const loadMore = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setLoadingMore(true);
    try {
      // New events land at the top and push older ones down, so the next page can repeat a few rows; those are dropped by id.
      const p = await fetchPage(call, have.current.length);
      if (!alive.current) return;
      const seen = new Set(have.current.map((e) => e.id));
      const fresh = p.items.filter((e) => !seen.has(e.id));
      have.current = [...have.current, ...fresh];
      setRows(have.current);
      // A page that adds nothing means the log is exhausted for us; never leave a button that cannot make progress.
      setTotal(fresh.length ? p.total : have.current.length);
      setFailed(false);
    } catch {
      if (alive.current) setFailed(true);
    } finally {
      busy.current = false;
      if (alive.current) setLoadingMore(false);
    }
  }, [call]); // eslint-disable-line react-hooks/exhaustive-deps

  const count = rows ? rows.length : 0;
  return { rows, total: Math.max(total, count), failed, loadingMore, hasMore: !!rows && count < total, load, loadMore };
}
