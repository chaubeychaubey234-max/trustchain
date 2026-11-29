import { useCallback, useEffect, useRef, useState } from "react";
import api, { errorMessage } from "../api/client";

/**
 * GET an endpoint with loading/error state. `interval` (ms) enables polling;
 * polling refreshes silently without flashing skeletons.
 */
export default function useApi(url, { interval = 0, enabled = true, params } = {}) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [refreshError, setRefreshError] = useState(null);
  const hasData = useRef(false);
  const [loading, setLoading] = useState(Boolean(url && enabled));
  const paramsKey = JSON.stringify(params || {});
  const mounted = useRef(true);

  const load = useCallback(
    async (silent = false) => {
      if (!url || !enabled) return;
      if (!silent) setLoading(true);
      try {
        const response = await api.get(url, { params: JSON.parse(paramsKey) });
        if (mounted.current) {
          setData(response.data);
          setError(null);
          setRefreshError(null);
        }
      } catch (err) {
        if (!mounted.current) return;
        // A failed background refresh keeps the data already on screen.
        if (silent && hasData.current) setRefreshError(errorMessage(err));
        else setError(errorMessage(err));
      } finally {
        if (mounted.current && !silent) setLoading(false);
      }
    },
    [url, enabled, paramsKey]
  );

  useEffect(() => {
    mounted.current = true;
    load();
    return () => {
      mounted.current = false;
    };
  }, [load]);

  useEffect(() => {
    if (!interval || !enabled) return undefined;
    const id = setInterval(() => {
      if (document.visibilityState === "visible") load(true);
    }, interval);
    return () => clearInterval(id);
  }, [interval, enabled, load]);

  hasData.current = data !== null;
  return { data, error, refreshError, loading, reload: load, setData };
}
