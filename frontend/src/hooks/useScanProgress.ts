import { useEffect, useRef, useState } from "react";

export type ScanEvent = { event: string; data: Record<string, unknown> };

const TERMINAL = new Set(["done", "cancelled", "error"]);

/** Stream scan progress via SSE; also exposes a refetch trigger. */
export function useScanProgress(repositoryId: string, active: boolean) {
  const [events, setEvents] = useState<ScanEvent[]>([]);
  const [lastEvent, setLastEvent] = useState<ScanEvent | null>(null);
  const [connected, setConnected] = useState(false);
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!active || !repositoryId) return;
    setEvents([]);
    setLastEvent(null);
    const source = new EventSource(`/api/repositories/${repositoryId}/scan-events`);
    sourceRef.current = source;
    source.onopen = () => setConnected(true);

    const record = (event: string) => (ev: MessageEvent) => {
      let data: Record<string, unknown> = {};
      try {
        data = JSON.parse(ev.data as string) as Record<string, unknown>;
      } catch {
        data = {};
      }
      const item = { event, data };
      setLastEvent(item);
      setEvents((prev) => [...prev.slice(-49), item]);
      if (TERMINAL.has(event)) source.close();
    };

    for (const name of ["progress", "started", "done", "cancelled", "error"]) {
      source.addEventListener(name, record(name) as EventListener);
    }
    source.onerror = () => {
      // SSE drop; caller can fall back to polling scan-status.
    };

    return () => {
      source.close();
      sourceRef.current = null;
      setConnected(false);
    };
  }, [repositoryId, active]);

  return { events, lastEvent, connected };
}
