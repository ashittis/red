import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";

interface State<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

// Minimal GET-with-state hook. `deps` re-fetch when they change; `reload` re-fetches on demand.
export function useApi<T>(path: string | null, deps: unknown[] = []): State<T> & { reload: () => void } {
  const [state, setState] = useState<State<T>>({ data: null, loading: !!path, error: null });

  const run = useCallback(() => {
    if (!path) return;
    setState((s) => ({ ...s, loading: true, error: null }));
    api
      .get<T>(path)
      .then((data) => setState({ data, loading: false, error: null }))
      .catch((e) => setState({ data: null, loading: false, error: e.message ?? "error" }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);

  useEffect(run, [run]);
  return { ...state, reload: run };
}
