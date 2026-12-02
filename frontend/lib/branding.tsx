"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, type BrandingOut } from "@/lib/api";

// Mirrors backend DEFAULT_BRANDING so the first paint (and an offline backend)
// still shows a coherent brand instead of empty strings.
const FALLBACK: BrandingOut = {
  company_name: "فایاتک",
  tagline: "عامل فروش هوشمند",
  login_title: "فایاتک — عامل فروش هوشمند",
  login_tagline: "کشف، تحلیل و پیگیری خودکار فرصت‌های فروش",
  logo_url: "/brand/logo.png",
};

interface BrandingContextValue {
  branding: BrandingOut;
  loading: boolean;
  refresh: () => Promise<void>;
}

const BrandingContext = createContext<BrandingContextValue | null>(null);

export function BrandingProvider({ children }: { children: ReactNode }) {
  const [branding, setBranding] = useState<BrandingOut>(FALLBACK);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const fetched = await api.branding.get();
      setBranding({ ...FALLBACK, ...fetched });
    } catch {
      // backend unreachable → keep the fallback brand, never block the UI
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const value = useMemo<BrandingContextValue>(
    () => ({ branding, loading, refresh }),
    [branding, loading, refresh]
  );

  return <BrandingContext.Provider value={value}>{children}</BrandingContext.Provider>;
}

export function useBranding(): BrandingContextValue {
  const ctx = useContext(BrandingContext);
  if (!ctx) throw new Error("useBranding باید داخل BrandingProvider استفاده شود");
  return ctx;
}

/**
 * Logo tile. The bundled logo ships on a light (non-transparent) background, so it is
 * rendered on a white rounded tile that reads as a deliberate badge in light and dark
 * themes alike. `next/image` is avoided because logo_url is dynamic (data: or external).
 */
export function BrandLogo({
  className = "h-10 w-10",
  rounded = "rounded-xl",
}: {
  className?: string;
  rounded?: string;
}) {
  const { branding } = useBranding();
  return (
    <span
      className={`flex shrink-0 items-center justify-center overflow-hidden bg-white ring-1 ring-slate-200 dark:ring-slate-700 ${rounded} ${className}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={branding.logo_url}
        alt={branding.company_name}
        className="h-full w-full object-contain"
      />
    </span>
  );
}
