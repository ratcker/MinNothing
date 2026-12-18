import { useCallback, useEffect, useRef, useState } from "react";

const formatter = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
});

export const formatDate = value => formatter.format(new Date(value));
export const reference = id => "НИ-" + String(id).padStart(6, "0");

async function request(path, options) {
  const response = await fetch("/api/" + path, options);
  if (!response.ok) throw new Error("Request failed");
  return response.json();
}

export function submitApplication() {
  return request("applications", { method: "POST", signal: AbortSignal.timeout(15000) });
}

// Keep each last successful result available if only one endpoint is down.
export function useRegistry() {
  const [history, setHistory] = useState({});
  const [stats, setStats] = useState({});
  const [loading, setLoading] = useState(true);
  const current = useRef(null);

  const refresh = useCallback(async () => {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setLoading(true);
    const { signal } = controller;
    const timeout = setTimeout(() => controller.abort(), 12000);

    async function load(path, update) {
      try {
        const data = await request(path, { signal });
        if (current.current === controller) update({ data, updated: new Date() });
      } catch {
        if (current.current === controller) update(previous => ({ ...previous, error: true }));
      }
    }

    await Promise.all([load("applications", setHistory), load("stats", setStats)]);
    clearTimeout(timeout);
    if (current.current === controller) setLoading(false);
  }, []);

  useEffect(() => {
    refresh();
    return () => {
      current.current.abort();
      current.current = null;
    };
  }, [refresh]);

  return { history, stats, loading, refresh };
}
