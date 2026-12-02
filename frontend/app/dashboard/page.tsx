"use client";

import Link from "next/link";
import {
  AlertTriangle,
  BadgeCheck,
  Coins,
  FileText,
  Handshake,
  Lightbulb,
  MessagesSquare,
  PlayCircle,
  Sparkles,
  Star,
  Trash2,
  Trophy,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatCard } from "@/components/StatCard";
import { SectionCard } from "@/components/SectionCard";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton, TableSkeleton } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { StatusPill } from "@/components/Badge";
import { FunnelChart } from "@/components/FunnelChart";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { api, ApiError } from "@/lib/api";
import { faNum, formatDate, formatDateTime, formatMoneyShort, formatPct } from "@/lib/format";
import {
  REPORT_STATUS_LABELS,
  REPORT_STATUS_TONES,
  RUN_KIND_LABELS,
  SOURCE_STATUS_LABELS,
  SOURCE_STATUS_TONES,
} from "@/lib/labels";
import { useAuth } from "@/lib/auth";

export default function DashboardPage() {
  return (
    <AppShell title="داشبورد">
      <DashboardContent />
    </AppShell>
  );
}

function DashboardContent() {
  const { canTriggerDailyRun } = useAuth();
  const { toast } = useToast();
  const stats = useApi(() => api.dashboard.stats(), []);
  const funnel = useApi(() => api.dashboard.funnel(90), []);
  const conversion = useApi(() => api.dashboard.sourceConversion(90), []);
  const lostReasons = useApi(() => api.dashboard.lostReasons(), []);
  const team = useApi(() => api.dashboard.teamPerformance(90), []);
  const reports = useApi(() => api.reports.list(6), []);

  async function runDaily() {
    try {
      const res = await api.operations.dailyRun();
      toast(res.message || "اجرای عملیات روزانه آغاز شد", "success");
      reports.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "خطا در شروع عملیات روزانه", "error");
    }
  }

  if (stats.loading) return <CardSkeleton count={8} />;
  if (stats.error || !stats.data) return <ErrorState message={stats.error ?? "خطا"} onRetry={stats.reload} />;

  const s = stats.data;

  return (
    <div className="space-y-6">
      {/* ردیف اقدام سریع */}
      <div className="card flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            عملیات روزانه فروش
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            کشف فرصت‌ها، تحلیل AI، امتیازدهی، تولید پیشنهاد و پیگیری مکالمات در یک چرخه کامل.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/operations" className="btn-secondary">
            جزئیات و زمان‌بندی
          </Link>
          <button
            type="button"
            className="btn-primary"
            onClick={runDaily}
            disabled={!canTriggerDailyRun}
            title={canTriggerDailyRun ? undefined : "نقش شما اجازه اجرای عملیات را ندارد"}
          >
            <PlayCircle size={17} aria-hidden />
            اجرای عملیات روزانه
          </button>
        </div>
      </div>

      {/* آمار کلیدی */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="کل فرصت‌ها" value={faNum(s.total_opportunities)} icon={<Lightbulb size={20} aria-hidden />} hint={`${faNum(s.new_today)} فرصت جدید امروز`} tone="indigo" />
        <StatCard label="سرنخ‌های واجد شرایط" value={faNum(s.qualified_leads)} icon={<BadgeCheck size={20} aria-hidden />} hint={`${faNum(s.high_priority)} فرصت با اولویت بالا`} tone="green" />
        <StatCard label="پیشنهادهای در انتظار تأیید" value={faNum(s.proposals_awaiting_approval)} icon={<FileText size={20} aria-hidden />} hint={`${faNum(s.proposals_generated)} پیشنهاد تولیدشده`} tone="amber" />
        <StatCard label="پیشنهادهای ارسال‌شده" value={faNum(s.proposals_submitted)} icon={<UserCheck size={20} aria-hidden />} hint={`${faNum(s.submission_failures)} ارسال ناموفق`} tone="indigo" />
        <StatCard label="پاسخ مشتری امروز" value={faNum(s.customer_replies_today)} icon={<MessagesSquare size={20} aria-hidden />} hint={`${faNum(s.active_negotiations)} مذاکره فعال`} tone="green" />
        <StatCard label="پروژه‌های موفق" value={faNum(s.won_projects)} icon={<Trophy size={20} aria-hidden />} hint={`ارزش: ${formatMoneyShort(s.won_value_irr)}`} tone="green" />
        <StatCard label="پروژه‌های ناموفق" value={faNum(s.lost_projects)} icon={<Trash2 size={20} aria-hidden />} hint={`${faNum(s.duplicates)} رکورد تکراری`} tone="red" />
        <StatCard label="ارجاع‌های باز" value={faNum(s.open_escalations)} icon={<AlertTriangle size={20} aria-hidden />} hint="نیازمند رسیدگی انسانی" tone={s.open_escalations > 0 ? "red" : "default"} />
      </div>

      {/* ارزش پایپلاین و مصرف AI */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <StatCard
          label="ارزش تخمینی پایپلاین (ریال)"
          value={formatMoneyShort(s.estimated_pipeline_value_irr)}
          icon={<Coins size={20} aria-hidden />}
          hint="فقط فرصت‌های دارای بودجه، در مراحل فعال — تخمین است نه درآمد قطعی"
          tone="indigo"
        />
        <StatCard
          label="ارزش پروژه‌های موفق (ریال)"
          value={formatMoneyShort(s.won_value_irr)}
          icon={<Handshake size={20} aria-hidden />}
          hint="مجموع بودجه فرصت‌های مرحله «موفق»"
          tone="green"
        />
        <StatCard
          label="مصرف AI امروز"
          value={`${faNum(s.ai_usage_today?.calls ?? 0)} فراخوانی`}
          icon={<Sparkles size={20} aria-hidden />}
          hint={`${faNum((s.ai_usage_today?.prompt_tokens ?? 0) + (s.ai_usage_today?.completion_tokens ?? 0))} توکن — هزینه تخمینی ${faNum((s.ai_usage_today?.estimated_cost_usd ?? 0).toFixed(4))} دلار`}
          tone="amber"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* قیف فروش */}
        <SectionCard title="قیف فروش (۹۰ روز اخیر)" description="از کشف تا موفقیت — رکوردهای کشف‌شده هرگز درآمد قطعی شمرده نمی‌شوند">
          {funnel.loading ? (
            <TableSkeleton rows={5} cols={2} />
          ) : funnel.error ? (
            <ErrorState message={funnel.error} onRetry={funnel.reload} />
          ) : funnel.data ? (
            <div className="space-y-5">
              <FunnelChart
                stages={[
                  { label: "کشف‌شده", value: funnel.data.funnel?.discovered ?? 0 },
                  { label: "واجد شرایط", value: funnel.data.funnel?.qualified ?? 0 },
                  { label: "پیشنهاد تولیدشده", value: funnel.data.funnel?.proposals_generated ?? 0 },
                  { label: "ارسال‌شده", value: funnel.data.funnel?.proposals_submitted ?? 0 },
                  { label: "پاسخ مشتری", value: funnel.data.funnel?.customer_replied ?? 0 },
                  { label: "مذاکره", value: funnel.data.funnel?.negotiation ?? 0 },
                  { label: "جلسه", value: funnel.data.funnel?.meeting ?? 0 },
                  { label: "موفق", value: funnel.data.funnel?.won ?? 0 },
                ]}
              />
              <div className="grid grid-cols-2 gap-2 border-t border-slate-200 pt-4 text-[11px] text-slate-500 sm:grid-cols-3 dark:border-slate-800 dark:text-slate-400">
                <span>کشف → واجد شرایط: <strong className="num">{formatPct(funnel.data.conversion?.discovery_to_qualified_pct)}</strong></span>
                <span>واجد شرایط → پیشنهاد: <strong className="num">{formatPct(funnel.data.conversion?.qualified_to_proposal_pct)}</strong></span>
                <span>پیشنهاد → ارسال: <strong className="num">{formatPct(funnel.data.conversion?.proposal_to_submission_pct)}</strong></span>
                <span>ارسال → پاسخ: <strong className="num">{formatPct(funnel.data.conversion?.submission_to_reply_pct)}</strong></span>
                <span>پاسخ → موفق: <strong className="num">{formatPct(funnel.data.conversion?.reply_to_won_pct)}</strong></span>
                <span>ناموفق: <strong className="num">{faNum(funnel.data.funnel?.lost ?? 0)}</strong></span>
              </div>
            </div>
          ) : null}
        </SectionCard>

        {/* سلامت منابع */}
        <SectionCard title="سلامت منابع اتصال" description="وضعیت واقعی هر منبع بر اساس آخرین آزمون و همگام‌سازی" padded={false}>
          {s.connector_health?.length ? (
            <table className="w-full text-right text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th scope="col" className="px-4 py-2.5 font-medium">منبع</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">وضعیت</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">فرصت‌ها</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">آخرین همگام‌سازی</th>
                  <th scope="col" className="px-4 py-2.5 font-medium">آخرین خطا</th>
                </tr>
              </thead>
              <tbody>
                {s.connector_health.map((c) => (
                  <tr key={c.key} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                    <td className="px-4 py-2.5 font-semibold text-slate-700 dark:text-slate-200">
                      {c.name_fa || c.key}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusPill
                        label={SOURCE_STATUS_LABELS[c.status] ?? c.status}
                        tone={SOURCE_STATUS_TONES[c.status] ?? "slate"}
                      />
                    </td>
                    <td className="num px-4 py-2.5">{faNum(c.opportunities)}</td>
                    <td className="px-4 py-2.5 text-slate-500 dark:text-slate-400">
                      {c.last_sync_at ? formatDate(c.last_sync_at) : "—"}
                    </td>
                    <td className="max-w-[12rem] truncate px-4 py-2.5 text-rose-600 dark:text-rose-400" title={c.last_error}>
                      {c.last_error || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-5">
              <EmptyState title="منبعی ثبت نشده است" description="منابع را از صفحه «منابع» پیکربندی کنید." />
            </div>
          )}
        </SectionCard>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* تبدیل منابع */}
        <SectionCard title="نرخ تبدیل منابع (۹۰ روز)" className="xl:col-span-1">
          {conversion.loading ? (
            <TableSkeleton rows={4} cols={3} />
          ) : conversion.error ? (
            <ErrorState message={conversion.error} onRetry={conversion.reload} />
          ) : !conversion.data?.length ? (
            <EmptyState title="داده‌ای برای نمایش نیست" />
          ) : (
            <table className="w-full text-right text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th scope="col" className="px-2 py-2 font-medium">منبع</th>
                  <th scope="col" className="px-2 py-2 font-medium">کشف</th>
                  <th scope="col" className="px-2 py-2 font-medium">واجد شرایط</th>
                  <th scope="col" className="px-2 py-2 font-medium">ارسال</th>
                  <th scope="col" className="px-2 py-2 font-medium">موفق</th>
                  <th scope="col" className="px-2 py-2 font-medium">نرخ</th>
                </tr>
              </thead>
              <tbody>
                {conversion.data.map((r) => (
                  <tr key={r.source} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                    <td className="px-2 py-2 font-medium text-slate-700 dark:text-slate-200">{r.name_fa || r.source}</td>
                    <td className="num px-2 py-2">{faNum(r.discovered)}</td>
                    <td className="num px-2 py-2">{faNum(r.qualified)}</td>
                    <td className="num px-2 py-2">{faNum(r.submitted)}</td>
                    <td className="num px-2 py-2">{faNum(r.won)}</td>
                    <td className="num px-2 py-2 text-primary-600 dark:text-primary-400">{formatPct(r.qualification_rate_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </SectionCard>

        {/* دلایل شکست */}
        <SectionCard title="دلایل از دست رفتن فرصت‌ها">
          {lostReasons.loading ? (
            <TableSkeleton rows={3} cols={2} />
          ) : lostReasons.error ? (
            <ErrorState message={lostReasons.error} onRetry={lostReasons.reload} />
          ) : !lostReasons.data?.length ? (
            <EmptyState title="فرصت ناموفقی ثبت نشده است" />
          ) : (
            <ul className="space-y-2 text-xs">
              {lostReasons.data.map((r) => (
                <li key={r.reason} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 dark:bg-slate-800/50">
                  <span className="text-slate-600 dark:text-slate-300">{r.reason}</span>
                  <span className="num rounded-full bg-rose-100 px-2 py-0.5 font-bold text-rose-700 dark:bg-rose-900/40 dark:text-rose-300">
                    {faNum(r.count)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        {/* عملکرد تیم */}
        <SectionCard title="عملکرد تیم (۹۰ روز)">
          {team.loading ? (
            <TableSkeleton rows={3} cols={3} />
          ) : team.error ? (
            <ErrorState message={team.error} onRetry={team.reload} />
          ) : !team.data?.length ? (
            <EmptyState title="عضوی برای نمایش نیست" />
          ) : (
            <table className="w-full text-right text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                  <th scope="col" className="px-2 py-2 font-medium">عضو</th>
                  <th scope="col" className="px-2 py-2 font-medium">فرصت‌ها</th>
                  <th scope="col" className="px-2 py-2 font-medium">موفق</th>
                  <th scope="col" className="px-2 py-2 font-medium">ارجاع حل‌شده</th>
                </tr>
              </thead>
              <tbody>
                {team.data.map((t) => (
                  <tr key={t.user_id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                    <td className="px-2 py-2 font-medium text-slate-700 dark:text-slate-200">
                      {t.full_name || t.username}
                    </td>
                    <td className="num px-2 py-2">{faNum(t.owned)}</td>
                    <td className="num px-2 py-2 text-emerald-600 dark:text-emerald-400">{faNum(t.won)}</td>
                    <td className="num px-2 py-2">{faNum(t.escalations_resolved)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </SectionCard>
      </div>

      {/* گزارش‌های اخیر */}
      <SectionCard
        title="گزارش‌های اجرای اخیر"
        padded={false}
        actions={
          <Link href="/reports" className="link text-xs">
            همه گزارش‌ها
          </Link>
        }
      >
        {reports.loading ? (
          <TableSkeleton rows={4} cols={4} />
        ) : reports.error ? (
          <div className="p-5">
            <ErrorState message={reports.error} onRetry={reports.reload} />
          </div>
        ) : !reports.data?.length ? (
          <div className="p-5">
            <EmptyState
              title="هنوز گزارشی وجود ندارد"
              description="پس از اولین اجرای عملیات روزانه، گزارش کامل اینجا نمایش داده می‌شود."
              action={
                <Link href="/operations" className="btn-primary btn-sm">
                  <Star size={14} aria-hidden />
                  شروع عملیات روزانه
                </Link>
              }
            />
          </div>
        ) : (
          <table className="w-full text-right text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th scope="col" className="px-4 py-2.5 font-medium">شناسه</th>
                <th scope="col" className="px-4 py-2.5 font-medium">نوع</th>
                <th scope="col" className="px-4 py-2.5 font-medium">وضعیت</th>
                <th scope="col" className="px-4 py-2.5 font-medium">شروع</th>
                <th scope="col" className="px-4 py-2.5 font-medium">فرصت جمع‌آوری‌شده</th>
                <th scope="col" className="px-4 py-2.5 font-medium">پیشنهاد</th>
                <th scope="col" className="px-4 py-2.5 font-medium">خطاها</th>
              </tr>
            </thead>
            <tbody>
              {reports.data.map((r) => (
                <tr key={r.id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50 dark:border-slate-800/60 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-2.5">
                    <Link href={`/reports/${r.id}`} className="link num font-semibold">
                      #{faNum(r.id)}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                    {RUN_KIND_LABELS[r.run_kind] ?? r.run_kind}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusPill
                      label={REPORT_STATUS_LABELS[r.status] ?? r.status}
                      tone={REPORT_STATUS_TONES[r.status] ?? "slate"}
                    />
                  </td>
                  <td className="px-4 py-2.5 text-slate-500 dark:text-slate-400">{formatDateTime(r.started_at)}</td>
                  <td className="num px-4 py-2.5">{faNum(r.stats?.opportunities_collected ?? 0)}</td>
                  <td className="num px-4 py-2.5">{faNum(r.stats?.proposals_generated ?? 0)}</td>
                  <td className="num px-4 py-2.5">
                    {r.error_count > 0 ? (
                      <span className="font-bold text-rose-600 dark:text-rose-400">{faNum(r.error_count)}</span>
                    ) : (
                      <span className="text-slate-400">۰</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </SectionCard>
    </div>
  );
}
