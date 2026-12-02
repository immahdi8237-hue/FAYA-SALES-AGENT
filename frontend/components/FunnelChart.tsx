"use client";

import { faNum } from "@/lib/format";

/**
 * نمودار قیف فروش (بدون وابستگی خارجی) — عرض هر مرحله متناسب با مقدار آن
 * و درصد تبدیل بین مراحل نمایش داده می‌شود.
 */
export function FunnelChart({
  stages,
}: {
  stages: Array<{ label: string; value: number }>;
}) {
  const max = Math.max(1, ...stages.map((s) => s.value));
  return (
    <div className="space-y-2" role="img" aria-label="نمودار قیف فروش">
      {stages.map((s, i) => {
        const pct = (s.value / max) * 100;
        const prev = i > 0 ? stages[i - 1].value : null;
        const conv = prev && prev > 0 ? Math.round((s.value / prev) * 100) : null;
        return (
          <div key={s.label}>
            <div className="mb-1 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
              <span className="font-medium text-slate-700 dark:text-slate-300">{s.label}</span>
              <span className="num flex items-center gap-2">
                {conv !== null && (
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] dark:bg-slate-800">
                    تبدیل: {faNum(conv)}٪
                  </span>
                )}
                <strong className="text-slate-800 dark:text-slate-100">{faNum(s.value)}</strong>
              </span>
            </div>
            <div className="flex justify-center">
              <div
                className="h-7 rounded-md bg-gradient-to-l from-primary-500 to-primary-600 transition-all"
                style={{ width: `${Math.max(pct, 2)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** نوار افقی ساده برای آمارهایی مثل نرخ تبدیل منابع. */
export function BarRow({
  label,
  value,
  max,
  suffix = "",
}: {
  label: string;
  value: number;
  max: number;
  suffix?: string;
}) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0;
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-600 dark:text-slate-300">{label}</span>
        <span className="num font-semibold text-slate-800 dark:text-slate-100">
          {faNum(value)}{suffix}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div className="h-full rounded-full bg-primary-500" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
