"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  CalendarClock,
  Play,
  RefreshCw,
  SearchCheck,
  ShieldCheck,
  Timer,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { StatCard } from "@/components/StatCard";
import { Badge, StatusPill } from "@/components/Badge";
import { DataTable, type Column } from "@/components/DataTable";
import { Field, Input, Select, Toggle } from "@/components/Field";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton, TableSkeleton } from "@/components/Loading";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { ApiError, api, type JobOut } from "@/lib/api";
import { faNum, formatDateTime } from "@/lib/format";
import { JOB_KIND_LABELS, JOB_STATUS_LABELS, JOB_STATUS_TONES } from "@/lib/labels";

const KIND_FILTER_OPTIONS = [
  { value: "", label: "همه انواع" },
  ...Object.entries(JOB_KIND_LABELS).map(([value, label]) => ({ value, label })),
];

export default function OperationsPage() {
  return (
    <AppShell title="عملیات روزانه">
      <OperationsContent />
    </AppShell>
  );
}

function OperationsContent() {
  const toast = useToast();
  const { isAdmin } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [kindFilter, setKindFilter] = useState("");

  const status = useApi(() => api.operations.status(), []);
  const jobs = useApi(() => api.operations.jobs(100, kindFilter || undefined), [kindFilter]);

  // اگر اجرای روزانه در جریان است، هر ۱۰ ثانیه وضعیت و شغل‌ها تازه شود
  const inProgress = status.data?.daily_run_in_progress ?? false;
  useEffect(() => {
    if (!inProgress) return;
    const t = setInterval(() => {
      status.reload();
      jobs.reload();
    }, 10000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inProgress]);

  const runDaily = async () => {
    setBusy("daily");
    try {
      const res = await api.operations.dailyRun();
      toast.success(res.message || "اجرای روزانه آغاز شد");
      status.reload();
      jobs.reload();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        toast.info("اجرای روزانه هم‌اکنون در جریان است؛ لطفاً منتظر بمانید.");
        status.reload();
      } else {
        toast.error(err instanceof Error ? err.message : "خطا در شروع اجرای روزانه");
      }
    } finally {
      setBusy(null);
    }
  };

  const runFollowup = async () => {
    setBusy("followup");
    try {
      const res = await api.operations.followupScan();
      toast.success(res.message || "پویش پیگیری آغاز شد");
      jobs.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در پویش پیگیری");
    } finally {
      setBusy(null);
    }
  };

  const columns: Column<JobOut>[] = [
    {
      key: "id",
      header: "شناسه",
      render: (j) => <span className="num font-bold">#{faNum(j.id)}</span>,
      sortValue: (j) => j.id,
    },
    { key: "kind", header: "نوع", render: (j) => JOB_KIND_LABELS[j.kind] ?? j.kind },
    {
      key: "status",
      header: "وضعیت",
      render: (j) => (
        <StatusPill label={JOB_STATUS_LABELS[j.status] ?? j.status} tone={JOB_STATUS_TONES[j.status] ?? "slate"} />
      ),
    },
    {
      key: "attempts",
      header: "تلاش‌ها",
      render: (j) => <span className="num">{faNum(j.attempts)}</span>,
    },
    {
      key: "started_at",
      header: "شروع",
      render: (j) => (
        <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(j.started_at)}</span>
      ),
      sortValue: (j) => j.started_at ?? "",
    },
    {
      key: "finished_at",
      header: "پایان",
      render: (j) => (
        <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(j.finished_at)}</span>
      ),
    },
    {
      key: "report",
      header: "گزارش",
      render: (j) => {
        const reportId = (j.result?.report_id ?? j.payload?.report_id) as number | undefined;
        return reportId ? (
          <Link href={`/reports/${reportId}`} className="link text-xs">
            مشاهده گزارش
          </Link>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        );
      },
    },
    {
      key: "error",
      header: "آخرین خطا",
      render: (j) =>
        j.last_error ? (
          <span className="block max-w-xs truncate text-xs text-rose-600 dark:text-rose-400" title={j.last_error}>
            {j.last_error}
          </span>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-5">
      {/* کنترل اجرا */}
      <SectionCard
        title="کنترل عملیات"
        description="اجرای کامل چرخه فروش: جمع‌آوری از منابع، تحلیل و امتیازدهی، تولید پیشنهاد، بررسی مکالمات و پیگیری‌ها."
        actions={
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              status.reload();
              jobs.reload();
            }}
          >
            <RefreshCw size={14} aria-hidden className="ml-1" />
            تازه‌سازی
          </button>
        }
      >
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void runDaily()}
            disabled={busy !== null || inProgress}
          >
            <Play size={16} aria-hidden className="ml-1" />
            {busy === "daily" ? "در حال شروع…" : "شروع عملیات روزانه"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void runFollowup()}
            disabled={busy !== null}
          >
            <SearchCheck size={16} aria-hidden className="ml-1" />
            {busy === "followup" ? "در حال اجرا…" : "پویش پیگیری‌ها"}
          </button>
          {inProgress && (
            <Badge tone="sky">
              <Timer size={12} aria-hidden />
              اجرای روزانه در جریان است — این صفحه به‌طور خودکار تازه می‌شود
            </Badge>
          )}
        </div>
      </SectionCard>

      {/* وضعیت زمان‌بند */}
      <SectionCard title="وضعیت زمان‌بند" description="مشخصات زمان‌بند داخلی و jobs ثبت‌شده در آن.">
        {status.loading ? (
          <CardSkeleton count={2} />
        ) : status.error ? (
          <ErrorState message={status.error} onRetry={status.reload} />
        ) : !status.data ? null : (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard
                label="زمان‌بند"
                value={status.data.scheduler_enabled ? "فعال" : "غیرفعال"}
                tone={status.data.scheduler_enabled ? "green" : "red"}
                icon={<CalendarClock size={20} aria-hidden />}
              />
              <StatCard
                label="اجرای روزانه"
                value={
                  status.data.daily_run_schedule?.enabled
                    ? `${faNum(String(status.data.daily_run_schedule.hour ?? 0).padStart(2, "0"))}:${faNum(
                        String(status.data.daily_run_schedule.minute ?? 0).padStart(2, "0")
                      )}`
                    : "غیرفعال"
                }
                tone={status.data.daily_run_schedule?.enabled ? "indigo" : "default"}
                icon={<Timer size={20} aria-hidden />}
                hint="ساعت اجرای خودکار روزانه"
              />
              <StatCard
                label="وضعیت فعلی"
                value={status.data.daily_run_in_progress ? "در حال اجرا" : "آزاد"}
                tone={status.data.daily_run_in_progress ? "amber" : "default"}
                hint={
                  status.data.daily_run_job_id
                    ? `شناسه job جاری: #${faNum(status.data.daily_run_job_id)}`
                    : undefined
                }
              />
              <StatCard
                label="jobs زمان‌بند"
                value={faNum(status.data.scheduler_jobs?.length ?? 0)}
                icon={<ShieldCheck size={20} aria-hidden />}
              />
            </div>

            {(status.data.scheduler_jobs?.length ?? 0) > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-right text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">شناسه job</th>
                      <th className="px-3 py-2 font-medium">نام</th>
                      <th className="px-3 py-2 font-medium">اجرای بعدی</th>
                      <th className="px-3 py-2 font-medium">تریگر</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(status.data.scheduler_jobs ?? []).map((j) => (
                      <tr key={j.id}>
                        <td className="num px-3 py-2 text-xs text-slate-500 dark:text-slate-400">{j.id}</td>
                        <td className="px-3 py-2 text-slate-700 dark:text-slate-200">{j.name}</td>
                        <td className="num px-3 py-2 text-xs text-slate-600 dark:text-slate-300" dir="ltr">
                          {j.next_run || "—"}
                        </td>
                        <td className="px-3 py-2 text-xs text-slate-500 dark:text-slate-400" dir="ltr">
                          {j.trigger}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </SectionCard>

      {/* ویرایش زمان‌بندی — فقط مدیر */}
      {isAdmin && <DailyRunScheduleCard onChanged={() => status.reload()} />}

      {/* جدول jobs */}
      <SectionCard
        title="تاریخچه jobها"
        description="همه jobهای اجرایی (روزانه، همگام‌سازی منبع، بررسی مکالمات، پویش پیگیری، بررسی سلامت)."
        padded={false}
        actions={
          <Select
            aria-label="فیلتر نوع job"
            options={KIND_FILTER_OPTIONS}
            value={kindFilter}
            onChange={(e) => setKindFilter(e.target.value)}
            className="w-44 !py-1.5 text-xs"
          />
        }
      >
        {jobs.loading ? (
          <TableSkeleton rows={8} cols={6} />
        ) : jobs.error ? (
          <div className="p-5">
            <ErrorState message={jobs.error} onRetry={jobs.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={jobs.data ?? []}
            keyOf={(j) => j.id}
            clientSort
            emptyTitle="jobی ثبت نشده است"
            emptyDescription="پس از اجرای عملیات روزانه یا همگام‌سازی منابع، jobها اینجا فهرست می‌شوند."
          />
        )}
      </SectionCard>
    </div>
  );
}

function DailyRunScheduleCard({ onChanged }: { onChanged: () => void }) {
  const toast = useToast();
  const settings = useApi(() => api.admin.settings(), []);
  const [hour, setHour] = useState("");
  const [minute, setMinute] = useState("");
  const [enabled, setEnabled] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const d = settings.data?.daily_run;
    if (d && !loaded) {
      setHour(String(d.hour ?? 3));
      setMinute(String(d.minute ?? 0));
      setEnabled(d.enabled ?? false);
      setLoaded(true);
    }
  }, [settings.data, loaded]);

  const save = async () => {
    const h = Number(hour);
    const m = Number(minute);
    if (!Number.isInteger(h) || h < 0 || h > 23 || !Number.isInteger(m) || m < 0 || m > 59) {
      toast.error("ساعت باید بین ۰ تا ۲۳ و دقیقه بین ۰ تا ۵۹ باشد");
      return;
    }
    setSaving(true);
    try {
      await api.admin.setDailyRun(h, m, enabled);
      toast.success("زمان‌بندی اجرای روزانه ذخیره شد");
      settings.reload();
      onChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در ذخیره زمان‌بندی");
    } finally {
      setSaving(false);
    }
  };

  return (
    <SectionCard
      title="زمان‌بندی اجرای روزانه"
      description="ساعت اجرای خودکار عملیات روزانه (به وقت سرور). فقط مدیر سیستم می‌تواند آن را تغییر دهد."
    >
      {settings.loading ? (
        <CardSkeleton count={1} />
      ) : settings.error ? (
        <ErrorState message={settings.error} onRetry={settings.reload} />
      ) : (
        <div className="flex flex-wrap items-end gap-4">
          <Field label="ساعت (۰ تا ۲۳)" required>
            <Input
              type="number"
              min={0}
              max={23}
              value={hour}
              onChange={(e) => setHour(e.target.value)}
              className="num w-24"
            />
          </Field>
          <Field label="دقیقه (۰ تا ۵۹)" required>
            <Input
              type="number"
              min={0}
              max={59}
              value={minute}
              onChange={(e) => setMinute(e.target.value)}
              className="num w-24"
            />
          </Field>
          <div className="pb-1.5">
            <Toggle checked={enabled} onChange={setEnabled} label="زمان‌بندی فعال باشد" />
          </div>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => void save()}
            disabled={saving}
          >
            {saving ? "در حال ذخیره…" : "ذخیره زمان‌بندی"}
          </button>
        </div>
      )}
    </SectionCard>
  );
}
