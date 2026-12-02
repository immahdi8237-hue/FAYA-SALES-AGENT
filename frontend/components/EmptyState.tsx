import type { ReactNode } from "react";
import { Inbox } from "lucide-react";

export function EmptyState({
  title = "داده‌ای وجود ندارد",
  description,
  icon,
  action,
}: {
  title?: string;
  description?: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 px-6 py-12 text-center dark:border-slate-700">
      <div className="text-slate-400 dark:text-slate-500">
        {icon ?? <Inbox size={40} strokeWidth={1.25} aria-hidden />}
      </div>
      <p className="text-sm font-medium text-slate-600 dark:text-slate-300">{title}</p>
      {description && (
        <p className="max-w-md text-xs text-slate-500 dark:text-slate-400">{description}</p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
