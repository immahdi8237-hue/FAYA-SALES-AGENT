"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowRight, Lightbulb } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { DataTable, type Column } from "@/components/DataTable";
import { Badge, StatusPill } from "@/components/Badge";
import { ErrorState } from "@/components/ErrorState";
import { LoadingBlock } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { ScorePill } from "@/components/ScorePill";
import { useApi } from "@/lib/useApi";
import { api } from "@/lib/api";
import { faNum, formatDateTime } from "@/lib/format";
import {
  INTENT_LABELS,
  REPORT_STATUS_LABELS,
  REPORT_STATUS_TONES,
  RUN_KIND_LABELS,
  SOURCE_STATUS_LABELS,
  SOURCE_STATUS_TONES,
} from "@/lib/labels";

export default function ReportDetailPage() {
  const params = useParams<{ id: string }>();
  return (
    <AppShell title="جزئیات گزارش اجرا">
      <ReportContent id={params.id} />
    </AppShell>
  );
}

type Row = Record<string, unknown>;

function str(v: unknown): string {
  return v === null || v === undefined ? "—" : String(v);
}

function num(v: unknown): number {
  const n = Number(v ?? 0);
  return Number.isNaN(n) ? 0 : n;
}

function ReportContent({ id }: { id: string }) {
  const report = useApi(() => api.reports.get(id), [id]);

  if (report.loading) return <LoadingBlock label="در حال بارگذاری گزارش…" />;
  if (report.error || !report.data) {
    return <ErrorState message={report.error ?? "گزارش یافت نشد"} onRetry={report.reload} />;
  }

  const r = report.data;
  const stats = r.stats ?? {};

  const opportunityCols: Column<Row>[] = [
    {
      key: "id",
      header: "شناسه",
      render: (row) => (
        <Link href={`/opportunities/${num(row.id)}`} className="link num font-semibold">
          #{faNum(num(row.id))}
        </Link>
      ),
    },
    {
      key: "title",
      header: "عنوان",
      render: (row) => <span className="max-w-md truncate block">{str(row.title)}</span>,
    },
    { key: "score", header: "امتیاز", render: (row) => <ScorePill score={row.score == null ? null : num(row.score)} /> },
    { key: "status", header: "وضعیت/مرحله", render: (row) => str(row.status ?? row.stage) },
  ];

  const proposalCols: Column<Row>[] = [
    {
      key: "id",
      header: "شناسه پیشنهاد",
      render: (row) => <span className="num">#{faNum(num(row.id))}</span>,
    },
    {
      key: "opportunity_id",
      header: "فرصت",
      render: (row) =>
        row.opportunity_id ? (
          <Link href={`/opportunities/${num(row.opportunity_id)}`} className="link num">
            #{faNum(num(row.opportunity_id))}
          </Link>
        ) : (
          "—"
        ),
    },
    { key: "status", header: "وضعیت", render: (row) => str(row.status) },
  ];

  const submissionCols: Column<Row>[] = [
    { key: "id", header: "شناسه", render: (row) => <span className="num">#{faNum(num(row.id))}</span> },
    { key: "status", header: "وضعیت", render: (row) => str(row.status) },
    { key: "external_ref", header: "ارجاع خارجی", render: (row) => str(row.external_ref) },
    {
      key: "error",
      header: "خطا",
      render: (row) =>
        row.error ? (
          <span className="text-rose-600 dark:text-rose-400">{str(row.error).slice(0, 80)}</span>
        ) : (
          "—"
        ),
    },
  ];

  const responseCols: Column<Row>[] = [
    {
      key: "message_id",
      header: "پیام",
      render: (row) => <span className="num">#{faNum(num(row.message_id))}</span>,
    },
    {
      key: "conversation_id",
      header: "مکالمه",
      render: (row) =>
        row.conversation_id ? (
          <Link href={`/conversations/${num(row.conversation_id)}`} className="link num">
            #{faNum(num(row.conversation_id))}
          </Link>
        ) : (
          "—"
        ),
    },
    {
      key: "intent",
      header: "نیت مشتری",
      render: (row) =>
        row.intent ? <Badge tone="violet">{INTENT_LABELS[str(row.intent)] ?? str(row.intent)}</Badge> : "—",
    },
  ];

  const perSourceCols: Column<Row>[] = [
    { key: "source", header: "منبع", render: (row) => str(row.source ?? row.key) },
    { key: "collected", header: "جمع‌آوری‌شده", render: (row) => <span className="num">{faNum(num(row.collected))}</span> },
    { key: "duplicates", header: "تکراری", render: (row) => <span className="num">{faNum(num(row.duplicates))}</span> },
    { key: "unmatched", header: "بدون انطباق", render: (row) => <span className="num">{faNum(num(row.unmatched))}</span> },
    {
      key: "status",
      header: "وضعیت",
      render: (row) =>
        row.status ? (
          <StatusPill
            label={SOURCE_STATUS_LABELS[str(row.status)] ?? str(row.status)}
            tone={SOURCE_STATUS_TONES[str(row.status)] ?? "slate"}
          />
        ) : (
          "—"
        ),
    },
  ];

  return (
    <div className="space-y-5">
      <Link href="/reports" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-primary-600 dark:text-slate-400">
        <ArrowRight size={14} aria-hidden />
        بازگشت به فهرست گزارش‌ها
      </Link>

      {/* سربرگ گزارش */}
      <div className="card flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h2 className="text-base font-extrabold text-slate-800 dark:text-slate-100">
            گزارش اجرای #{faNum(r.id)}
          </h2>
          <p className="num mt-1 text-xs text-slate-500 dark:text-slate-400">
            {RUN_KIND_LABELS[r.run_kind] ?? r.run_kind} — شروع: {formatDateTime(r.started_at)} — پایان:{" "}
            {formatDateTime(r.finished_at)}
          </p>
        </div>
        <StatusPill
          label={REPORT_STATUS_LABELS[r.status] ?? r.status}
          tone={REPORT_STATUS_TONES[r.status] ?? "slate"}
        />
      </div>

      {/* آمار کلیدی */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        {Object.entries(stats).map(([k, v]) => (
          <div key={k} className="card p-4">
            <p className="text-[11px] text-slate-400">{k}</p>
            <p className="num mt-1 text-xl font-extrabold text-slate-800 dark:text-slate-100">
              {typeof v === "number" ? faNum(v) : str(v)}
            </p>
          </div>
        ))}
        {Object.keys(stats).length === 0 && (
          <p className="col-span-full text-xs text-slate-400">آماری در این گزارش ثبت نشده است.</p>
        )}
      </div>

      {/* توصیه‌ها */}
      <SectionCard title="توصیه‌های گزارش (فارسی)">
        {!r.recommendations_fa?.length ? (
          <EmptyState title="توصیه‌ای ثبت نشده است" />
        ) : (
          <ul className="space-y-2">
            {r.recommendations_fa.map((rec, i) => (
              <li
                key={i}
                className="flex items-start gap-2 rounded-lg bg-primary-50/60 px-3 py-2.5 text-xs leading-6 text-primary-900 dark:bg-primary-950/30 dark:text-primary-200"
              >
                <Lightbulb size={15} className="mt-0.5 shrink-0 text-primary-500" aria-hidden />
                {rec}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <SectionCard title="عملکرد به تفکیک منبع" padded={false}>
          {!r.per_source?.length ? (
            <div className="p-5"><EmptyState title="داده‌ای ثبت نشده است" /></div>
          ) : (
            <DataTable columns={perSourceCols} rows={r.per_source as Row[]} keyOf={(row) => str(row.source ?? row.key)} />
          )}
        </SectionCard>

        <SectionCard title="فرصت‌های این اجرا" padded={false}>
          {!r.opportunities?.length ? (
            <div className="p-5"><EmptyState title="فرصت جدیدی در این اجرا ثبت نشده است" /></div>
          ) : (
            <DataTable
              columns={opportunityCols}
              rows={r.opportunities as Row[]}
              keyOf={(row) => num(row.id)}
            />
          )}
        </SectionCard>

        <SectionCard title="پیشنهادهای تولیدشده" padded={false}>
          {!r.proposals?.length ? (
            <div className="p-5"><EmptyState title="پیشنهادی تولید نشده است" /></div>
          ) : (
            <DataTable columns={proposalCols} rows={r.proposals as Row[]} keyOf={(row) => num(row.id)} />
          )}
        </SectionCard>

        <SectionCard title="ارسال‌ها" padded={false}>
          {!r.submissions?.length ? (
            <div className="p-5"><EmptyState title="ارسالی انجام نشده است" /></div>
          ) : (
            <DataTable columns={submissionCols} rows={r.submissions as Row[]} keyOf={(row) => num(row.id)} />
          )}
        </SectionCard>

        <SectionCard title="پاسخ‌های جدید مشتری" padded={false}>
          {!r.new_responses?.length ? (
            <div className="p-5"><EmptyState title="پاسخ جدیدی دریافت نشده است" /></div>
          ) : (
            <DataTable columns={responseCols} rows={r.new_responses as Row[]} keyOf={(row) => num(row.message_id)} />
          )}
        </SectionCard>

        <SectionCard title="ارجاعات (Escalations)">
          {!r.escalations?.length ? (
            <EmptyState title="ارجاعی ثبت نشده است" />
          ) : (
            <ul className="space-y-2 text-xs">
              {(r.escalations as Row[]).map((e, i) => (
                <li key={i} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                  {e.id ? (
                    <span className="num font-bold text-slate-500">#{faNum(num(e.id))} — </span>
                  ) : null}
                  {e.opportunity_id ? (
                    <Link href={`/opportunities/${num(e.opportunity_id)}`} className="link num">
                      فرصت #{faNum(num(e.opportunity_id))}
                    </Link>
                  ) : null}
                  {e.conversation_id ? (
                    <Link href={`/conversations/${num(e.conversation_id)}`} className="link num mr-2">
                      مکالمه #{faNum(num(e.conversation_id))}
                    </Link>
                  ) : null}
                  <span className="mt-1 block text-slate-600 dark:text-slate-300">
                    {str(e.reason_fa || e.reason)}
                  </span>
                  {e.urgency ? <Badge tone="orange">{str(e.urgency)}</Badge> : null}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>

      {/* خطاها */}
      <SectionCard title="خطاهای اجرا" description="هر خطا ثبت می‌شود و چرخه را متوقف نمی‌کند">
        {!r.errors?.length ? (
          <EmptyState title="بدون خطا" description="این اجرا هیچ خطایی ثبت نکرده است." />
        ) : (
          <ul className="space-y-1.5">
            {r.errors.map((e, i) => (
              <li
                key={i}
                className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] leading-5 text-rose-700 dark:border-rose-900/50 dark:bg-rose-950/30 dark:text-rose-300"
              >
                {typeof e === "string" ? e : JSON.stringify(e)}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {!!r.search_profiles_used?.length && (
        <SectionCard title="پروفایل‌های جستجوی استفاده‌شده">
          <div className="flex flex-wrap gap-1.5">
            {r.search_profiles_used.map((p, i) => (
              <Badge key={i} tone="indigo">
                {typeof p === "string" ? p : str((p as Row).name ?? (p as Row).id)}
              </Badge>
            ))}
          </div>
        </SectionCard>
      )}
    </div>
  );
}
