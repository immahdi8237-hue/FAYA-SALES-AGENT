import { formatScore } from "@/lib/format";
import { PRIORITY_LABELS } from "@/lib/labels";

/**
 * امتیاز سرنخ ۰ تا ۱۰۰ با سطوح رنگی:
 * >=۸۵ سبز | ۷۰-۸۴ لایم | ۵۰-۶۹ کهربایی | ۳۰-۴۹ نارنجی | <۳۰ قرمز
 */
export function ScorePill({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined || Number.isNaN(score)) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-500 dark:bg-slate-800 dark:text-slate-400">
        بدون امتیاز
      </span>
    );
  }
  let tone = "bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300";
  let classification = "unsuitable";
  if (score >= 85) {
    tone = "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300";
    classification = "excellent";
  } else if (score >= 70) {
    tone = "bg-lime-100 text-lime-700 dark:bg-lime-900/40 dark:text-lime-300";
    classification = "high";
  } else if (score >= 50) {
    tone = "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300";
    classification = "moderate";
  } else if (score >= 30) {
    tone = "bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-300";
    classification = "low";
  }
  return (
    <span
      title={PRIORITY_LABELS[classification]}
      className={`num inline-flex min-w-[2.5rem] items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-bold ${tone}`}
    >
      {formatScore(score)}
    </span>
  );
}
