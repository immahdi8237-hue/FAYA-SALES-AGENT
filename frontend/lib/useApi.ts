"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";

interface UseApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

/**
 * هوک دریافت داده از API با الگوی fetch + React hooks:
 * - اجرای خودکار روی mount و با تغییر کلیدها
 * - تابع reload برای به‌روزرسانی دستی بعد از Mutationها
 * - مدیریت خطای فارسی (ApiError.detail)
 */
export function useApi<T>(
  fetcher: () => Promise<T>,
  deps: ReadonlyArray<unknown> = [],
  options: { enabled?: boolean } = {}
): UseApiState<T> & { reload: () => void; setData: (updater: T | ((prev: T | null) => T)) => void } {
  const { enabled = true } = options;
  const [state, setState] = useState<UseApiState<T>>({ data: null, loading: enabled, error: null });
  const mounted = useRef(true);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const load = useCallback(async () => {
    if (!enabled) return;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await fetcherRef.current();
      if (mounted.current) setState({ data, loading: false, error: null });
    } catch (err) {
      if (!mounted.current) return;
      const message =
        err instanceof ApiError ? err.detail : "خطای نامشخص در دریافت اطلاعات";
      setState({ data: null, loading: false, error: message });
    }
  }, [enabled]);

  useEffect(() => {
    mounted.current = true;
    load();
    return () => {
      mounted.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, ...deps]);

  const setData = useCallback((updater: T | ((prev: T | null) => T)) => {
    setState((s) => ({
      ...s,
      data: typeof updater === "function" ? (updater as (prev: T | null) => T)(s.data) : updater,
    }));
  }, []);

  return { ...state, reload: load, setData };
}
