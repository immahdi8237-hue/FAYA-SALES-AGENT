"use client";

import Link from "next/link";
import { FileBarChart } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { DataTable, type Column } from "@/components/DataTable";
import { StatusPill } from "@/components/Badge";
import { ErrorState } from "@/components/ErrorState";
import { TableSkeleton } from "@/components/Loading";
import { useApi } from "@/lib/useApi";
import { api, type ReportListItem } from "@/lib/api";
import { faNum, formatDateTime } from "@/lib/format";
import { REPORT_STATUS_LABELS, REPORT_STATUS_TONES, RUN_KIND_LABELS } from "@/lib/labels";

export default function ReportsPage() {
  return (
    <AppShell title="گزارش‌های اجرا">
      <ReportsContent />
    </AppShell>
  );
}

function ReportsContent() {
  const reports = useApi(() => api.reports.list(100), []);

  const columns: Column<ReportListItem>[] = [
    {
      key: "id",
      header: "شناسه",
      render: (r) => (
        <Link href={`/reports/${r.id}`} className="link num font-bold">
          #{faNum(r.id)}
        </Link>
      ),
      sortValue: (r) => r.id,
    },
    {
      key: "run_kind",
      header: "نوع اجرا",
      render: (r) => RUN_KIND_LABELS[r.run_kind] ?? r.run_kind,
    },
    {
      key: "status",
      header: "وضعیت",
      render: (r) => (
        <StatusPill
          label={REPORT_STATUS_LABELS[r.status] ?? r.status}
          tone={REPORT_STATUS_TONES[r.status] ?? "slate"}
        />
      ),
    },
    {
      key: "started_at",
      header: "شروع",
      render: (r) => <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(r.started_at)}</span>,
      sortValue: (r) => r.started_at ?? "",
    },
    {
      key: "finished_at",
      header: "پایان",
      render: (r) => <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(r.finished_at)}</span>,
    },
    { key: "collected", header: "فرصت جمع‌آوری‌شده", render: (r) => <span className="num">{faNum(r.stats?.opportunities_collected ?? 0)}</span> },
    { key: "analyzed", header: "تحلیل‌شده", render: (r) => <span className="num">{faNum(r.stats?.analyzed ?? 0)}</span> },
    { key: "proposals", header: "پیشنهاد تولیدشده", render: (r) => <span className="num">{faNum(r.stats?.proposals_generated ?? 0)}</span> },
    { key: "submitted", header: "ارسال تأییدشده", render: (r) => <span className="num">{faNum(r.stats?.submissions_confirmed ?? 0)}</span> },
    { key: "responses", header: "پاسخ جدید مشتری", render: (r) => <span className="num">{faNum(r.stats?.new_customer_responses ?? 0)}</span> },
    {
      key: "errors",
      header: "خطاها",
      render: (r) =>
        r.error_count > 0 ? (
          <span className="num font-bold text-rose-600 dark:text-rose-400">{faNum(r.error_count)}</span>
        ) : (
          <span className="num text-slate-400">۰</span>
        ),
      sortValue: (r) => r.error_count,
    },
  ];

  return (
    <SectionCard
      title="گزارش‌های اجرای عملیات روزانه"
      description="هر اجرا (دستی یا زمان‌بندی‌شده) گزارشی کامل با پیوند به رکوردهای واقعی تولید می‌کند."
      padded={false}
    >
      {reports.loading ? (
        <TableSkeleton rows={8} cols={6} />
      ) : reports.error ? (
        <div className="p-5">
          <ErrorState message={reports.error} onRetry={reports.reload} />
        </div>
      ) : (
        <DataTable
          columns={columns}
          rows={reports.data ?? []}
          keyOf={(r) => r.id}
          clientSort
          emptyTitle="هنوز گزارشی وجود ندارد"
          emptyDescription="پس از اولین اجرای عملیات روزانه، گزارش آن اینجا ثبت می‌شود."
        />
      )}
      {!reports.loading && !reports.error && (reports.data?.length ?? 0) === 0 && (
        <p className="px-5 pb-4 text-center text-[11px] text-slate-400">
          <FileBarChart size={13} className="ml-1 inline" aria-hidden />
          می‌توانید اجرا را از صفحه «عملیات روزانه» آغاز کنید.
        </p>
      )}
    </SectionCard>
  );
}
