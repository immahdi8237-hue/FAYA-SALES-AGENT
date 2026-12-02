"use client";

import { AlertTriangle, RotateCw } from "lucide-react";

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center gap-3 rounded-xl border border-rose-200 bg-rose-50 px-6 py-10 text-center dark:border-rose-900/50 dark:bg-rose-950/30"
    >
      <AlertTriangle className="text-rose-500" size={36} strokeWidth={1.5} aria-hidden />
      <p className="max-w-lg text-sm font-medium text-rose-700 dark:text-rose-300">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary btn-sm">
          <RotateCw size={14} aria-hidden />
          تلاش مجدد
        </button>
      )}
    </div>
  );
}
