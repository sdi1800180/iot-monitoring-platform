import { useEffect, useState } from 'react';
import { fetchSnapshot, type Snapshot } from './api';
export function useMonitor(paused: boolean) {
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [updated, setUpdated] = useState<Date | null>(null);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      try {
        const snapshot = await fetchSnapshot(controller.signal);
        if (!controller.signal.aborted) { setData(snapshot); setError(null); setUpdated(new Date()); }
      } catch (failure) {
        if (!disposed) setError(failure instanceof Error ? failure.message : 'Unable to load data');
      } finally {
        clearTimeout(timeout);
        if (!disposed && !paused) timer = setTimeout(poll, 3000);
      }
    }
    let disposed = false;
    void poll();
    return () => { disposed = true; controller.abort(); clearTimeout(timer); };
  }, [paused, revision]);
  return { data, error, updated, refresh: () => setRevision(value => value + 1) };
}
