"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, SlidersHorizontal } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { DataTable, type Column } from "@/components/DataTable";
import { ErrorState } from "@/components/ErrorState";
import { TableSkeleton } from "@/components/Loading";
import { ScorePill } from "@/components/ScorePill";
import { Badge, StatusPill } from "@/components/Badge";
import { Input, Select, Checkbox } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { api, type OpportunityListItem } from "@/lib/api";
import { faNum, formatMoneyShort, formatRelative } from "@/lib/format";
import {
  PRIORITY_LABELS,
  PRIORITY_TONES,
  PROPOSAL_STATUS_LABELS,
  PROPOSAL_STATUS_TONES,
  STAGE_LABELS,
  STAGE_TONES,
} from "@/lib/labels";

export default function OpportunitiesPage() {
  return (
    <AppShell title="فرصت‌های فروش">
      <OpportunitiesContent />
    </AppShell>
  );
}

function OpportunitiesContent() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [source, setSource] = useState("");
  const [stage, setStage] = useState("");
  const [priority, setPriority] = useState("");
  const [minScore, setMinScore] = useState("");
  const [includeDuplicates, setIncludeDuplicates] = useState(false);
  const [includeUnmatched, setIncludeUnmatched] = useState(false);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const sources = useApi(() => api.sources.list(), []);
  const stages = useApi(() => api.pipeline.stages(), []);

  const queryParams = useMemo(
    () => ({
      q,
      source,
      stage,
      priority,
      min_score: minScore === "" ? undefined : Number(minScore),
      include_duplicates: includeDuplicates,
      include_unmatched: includeUnmatched,
      page,
      page_size: pageSize,
    }),
    [q, source, stage, priority, minScore, includeDuplicates, includeUnmatched, page]
  );

  const list = useApi(() => api.opportunities.list(queryParams), [
    q, source, stage, priority, minScore, includeDuplicates, includeUnmatched, page,
  ]);

  const stageNameMap = useMemo(() => {
    const m: Record<string, string> = {};
    (stages.data ?? []).forEach((s) => {
      m[s.key] = s.name_fa;
    });
    return m;
  }, [stages.data]);

  const columns: Column<OpportunityListItem>[] = [
    {
      key: "title",
      header: "عنوان فرصت",
      render: (o) => (
        <div className="min-w-0">
          <p className="max-w-md truncate font-semibold text-slate-800 dark:text-slate-100" title={o.title}>
            {o.title}
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400 dark:text-slate-500">
            {o.is_duplicate && <Badge tone="orange">تکراری</Badge>}
            {o.proposal_status && (
              <StatusPill
                label={PROPOSAL_STATUS_LABELS[o.proposal_status] ?? o.proposal_status}
                tone={PROPOSAL_STATUS_TONES[o.proposal_status] ?? "slate"}
              />
            )}
            <span>{o.collected_at ? formatRelative(o.collected_at) : ""}</span>
          </p>
        </div>
      ),
      sortValue: (o) => o.title,
    },
    {
      key: "source",
      header: "منبع",
      render: (o) => (
        <span className="whitespace-nowrap text-xs text-slate-600 dark:text-slate-300">
          {o.source?.name_fa || o.source?.key || "—"}
        </span>
      ),
    },
    {
      key: "score",
      header: "امتیاز",
      render: (o) => <ScorePill score={o.score} />,
      sortValue: (o) => o.score,
    },
    {
      key: "priority",
      header: "اولویت",
      render: (o) =>
        o.priority ? (
          <StatusPill
            label={PRIORITY_LABELS[o.priority] ?? o.priority}
            tone={PRIORITY_TONES[o.priority] ?? "slate"}
          />
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: "stage",
      header: "مرحله",
      render: (o) => (
        <StatusPill
          label={stageNameMap[o.stage] ?? STAGE_LABELS[o.stage] ?? o.stage}
          tone={STAGE_TONES[o.stage] ?? "slate"}
        />
      ),
    },
    {
      key: "budget",
      header: "بودجه",
      render: (o) => (
        <span className="num whitespace-nowrap text-xs text-slate-600 dark:text-slate-300">
          {o.budget?.min != null || o.budget?.max != null
            ? o.budget.min != null && o.budget.max != null
              ? `${formatMoneyShort(o.budget.min)} تا ${formatMoneyShort(o.budget.max)}`
              : formatMoneyShort(o.budget.max ?? o.budget.min)
            : "—"}
        </span>
      ),
      sortValue: (o) => o.budget?.max ?? o.budget?.min ?? null,
    },
    {
      key: "owner",
      header: "مسئول",
      render: (o) => (
        <span className="whitespace-nowrap text-xs text-slate-500 dark:text-slate-400">
          {o.owner?.name ?? "—"}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <SectionCard
        title="جستجو و فیلترها"
        description="نتایج به‌ترتیب امتیاز (نزولی) مرتب شده‌اند."
        actions={
          <span className="num text-xs text-slate-500 dark:text-slate-400">
            {list.data ? `${faNum(list.data.total)} رکورد` : ""}
          </span>
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <div className="relative xl:col-span-2">
            <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">
              <Search size={15} aria-hidden />
            </span>
            <Input
              aria-label="جستجوی متنی"
              placeholder="جستجو در عنوان و توضیحات…"
              className="pr-9"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <Select
            aria-label="فیلتر منبع"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setPage(1);
            }}
            options={[
              { value: "", label: "همه منابع" },
              ...(sources.data ?? []).map((s) => ({ value: s.key, label: s.name_fa || s.name })),
            ]}
          />
          <Select
            aria-label="فیلتر مرحله"
            value={stage}
            onChange={(e) => {
              setStage(e.target.value);
              setPage(1);
            }}
            options={[
              { value: "", label: "همه مراحل" },
              ...(stages.data ?? []).map((s) => ({ value: s.key, label: s.name_fa })),
              ...Object.entries(STAGE_LABELS)
                .filter(([k]) => !(stages.data ?? []).some((s) => s.key === k))
                .map(([k, v]) => ({ value: k, label: v })),
            ]}
          />
          <Select
            aria-label="فیلتر اولویت"
            value={priority}
            onChange={(e) => {
              setPriority(e.target.value);
              setPage(1);
            }}
            options={[
              { value: "", label: "همه اولویت‌ها" },
              ...["excellent", "high", "moderate", "low", "unsuitable"].map((p) => ({
                value: p,
                label: PRIORITY_LABELS[p],
              })),
            ]}
          />
          <div className="flex items-center gap-2">
            <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">
              <SlidersHorizontal size={14} aria-hidden /> حداقل امتیاز:
            </span>
            <Input
              aria-label="حداقل امتیاز"
              type="number"
              min={0}
              max={100}
              placeholder="۰"
              value={minScore}
              onChange={(e) => {
                setMinScore(e.target.value);
                setPage(1);
              }}
            />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-5">
          <Checkbox
            checked={includeDuplicates}
            onChange={(v) => {
              setIncludeDuplicates(v);
              setPage(1);
            }}
            label="نمایش رکوردهای تکراری"
          />
          <Checkbox
            checked={includeUnmatched}
            onChange={(v) => {
              setIncludeUnmatched(v);
              setPage(1);
            }}
            label="نمایش فرصت‌های بدون انطباق با خدمات"
          />
        </div>
      </SectionCard>

      <SectionCard padded={false}>
        {list.loading ? (
          <TableSkeleton rows={8} cols={6} />
        ) : list.error ? (
          <div className="p-5">
            <ErrorState message={list.error} onRetry={list.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={list.data?.items ?? []}
            keyOf={(o) => o.id}
            onRowClick={(o) => router.push(`/opportunities/${o.id}`)}
            page={list.data?.page ?? page}
            pageSize={list.data?.page_size ?? pageSize}
            total={list.data?.total ?? 0}
            onPageChange={setPage}
            emptyTitle="فرصتی مطابق فیلترها یافت نشد"
            emptyDescription="فیلترها را تغییر دهید یا عملیات روزانه را اجرا کنید تا فرصت‌های جدید کشف شوند."
          />
        )}
      </SectionCard>
    </div>
  );
}
