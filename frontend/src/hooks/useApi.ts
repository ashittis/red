import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";

interface State<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

interface Options {
  // Poll the endpoint every `intervalMs` (live updates). Omit for fetch-once-on-mount.
  intervalMs?: number;
}

// Minimal GET-with-state hook. `deps` re-fetch when they change; `reload` re-fetches on
// demand; `intervalMs` polls so the view updates live as the backend refreshes.
export function useApi<T>(
  path: string | null, deps: unknown[] = [], options: Options = {},
): State<T> & { reload: () => void } {
  const [state, setState] = useState<State<T>>({ data: null, loading: !!path, error: null });
  const { intervalMs } = options;

  const run = useCallback(() => {
    if (!path) return;
    // Background polls refresh data silently (no loading flicker); only the first load
    // and dep changes show the loading state.
    setState((s) => ({ ...s, loading: s.data === null, error: null }));
    api
      .get<T>(path)
      .then((data) => setState({ data, loading: false, error: null }))
      .catch((e) => setState((s) => ({ data: s.data, loading: false, error: e.message ?? "error" })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);

  useEffect(run, [run]);

  useEffect(() => {
    if (!path || !intervalMs) return;
    const id = setInterval(run, intervalMs);
    return () => clearInterval(id);
  }, [run, path, intervalMs]);

  return { ...state, reload: run };
}
