"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowRight,
  BrainCircuit,
  CheckCircle2,
  ExternalLink,
  FilePlus2,
  GitMerge,
  Link2,
  ListChecks,
  MessageSquarePlus,
  Send,
  Sparkles,
  ThumbsDown,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { ScorePill } from "@/components/ScorePill";
import { ErrorState } from "@/components/ErrorState";
import { LoadingBlock } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { ConfirmDialog, Modal } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { Field, Input, Select, Textarea } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, ApiError, type AnalysisOut, type ProposalOut } from "@/lib/api";
import { faNum, formatDate, formatDateTime, formatMoneyShort, formatPct } from "@/lib/format";
import {
  CAPABILITY_MATCH_LABELS,
  CAPABILITY_MATCH_TONES,
  PRIORITY_LABELS,
  PRIORITY_TONES,
  PROPOSAL_STATUS_LABELS,
  PROPOSAL_STATUS_TONES,
  PROPOSAL_STYLE_LABELS,
  STAGE_LABELS,
  STAGE_TONES,
  SUBMISSION_MODE_LABELS,
  SUBMISSION_STATUS_LABELS,
  SUBMISSION_STATUS_TONES,
} from "@/lib/labels";

export default function OpportunityDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  return (
    <AppShell title="جزئیات فرصت">
      <OpportunityContent id={id} />
    </AppShell>
  );
}

function OpportunityContent({ id }: { id: string }) {
  const { canWriteOpportunities, canApproveProposals, canSubmitProposals, isSalesManager } = useAuth();
  const { toast } = useToast();
  const detail = useApi(() => api.opportunities.get(id), [id]);
  const stages = useApi(() => api.pipeline.stages(), []);

  const [stageTarget, setStageTarget] = useState("");
  const [lostReason, setLostReason] = useState("");
  const [note, setNote] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [proposalModal, setProposalModal] = useState<ProposalOut | null>(null);
  const [proposalEdit, setProposalEdit] = useState("");
  const [rejectModal, setRejectModal] = useState<ProposalOut | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [submitConfirm, setSubmitConfirm] = useState<ProposalOut | null>(null);
  const [mergeIds, setMergeIds] = useState<number[]>([]);

  const stageNameMap = useMemo(() => {
    const m: Record<string, string> = {};
    (stages.data ?? []).forEach((s) => {
      m[s.key] = s.name_fa;
    });
    return m;
  }, [stages.data]);

  const stageOptions = useMemo(() => {
    const list = (stages.data ?? []).map((s) => ({ value: s.key, label: s.name_fa }));
    if (!list.length) {
      return Object.entries(STAGE_LABELS).map(([value, label]) => ({ value, label }));
    }
    return list;
  }, [stages.data]);

  async function act(key: string, fn: () => Promise<unknown>, successMsg: string) {
    setBusy(key);
    try {
      await fn();
      toast(successMsg, "success");
      detail.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  if (detail.loading) return <LoadingBlock label="در حال بارگذاری فرصت…" />;
  if (detail.error || !detail.data) {
    return <ErrorState message={detail.error ?? "فرصت یافت نشد"} onRetry={detail.reload} />;
  }

  const o = detail.data;
  const latestAnalysis = o.analyses?.[0] ?? null;
  const latestScore = o.lead_scores?.[0] ?? null;

  return (
    <div className="space-y-6">
      <Link
        href="/opportunities"
        className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-primary-600 dark:text-slate-400"
      >
        <ArrowRight size={14} aria-hidden />
        بازگشت به فهرست فرصت‌ها
      </Link>

      {/* سربرگ */}
      <div className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-extrabold leading-8 text-slate-800 dark:text-slate-100">
              {o.title}
            </h2>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <StatusPill
                label={stageNameMap[o.stage] ?? STAGE_LABELS[o.stage] ?? o.stage}
                tone={STAGE_TONES[o.stage] ?? "slate"}
              />
              {o.priority && (
                <StatusPill
                  label={PRIORITY_LABELS[o.priority] ?? o.priority}
                  tone={PRIORITY_TONES[o.priority] ?? "slate"}
                />
              )}
              {o.is_duplicate && <Badge tone="orange">تکراری</Badge>}
              <span>منبع: {o.source?.name_fa || o.source?.key || "—"}</span>
              {o.published_at && <span>انتشار: {formatDate(o.published_at)}</span>}
              {o.collected_at && <span>جمع‌آوری: {formatDate(o.collected_at)}</span>}
              {o.deadline && <span>مهلت: {formatDate(o.deadline)}</span>}
            </div>
            {o.url && (
              <a
                href={o.url}
                target="_blank"
                rel="noopener noreferrer"
                className="link mt-2 inline-flex items-center gap-1 text-xs"
              >
                <ExternalLink size={13} aria-hidden />
                مشاهده در منبع اصلی
              </a>
            )}
          </div>
          <div className="flex flex-col items-center gap-1">
            <ScorePill score={o.score} />
            <span className="text-[11px] text-slate-400">امتیاز سرنخ</span>
          </div>
        </div>

        {/* بودجه و اطلاعات کلیدی */}
        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-200 pt-4 text-xs md:grid-cols-4 dark:border-slate-800">
          <div>
            <p className="text-slate-400">بودجه</p>
            <p className="num mt-1 font-bold text-slate-700 dark:text-slate-200">
              {o.budget?.min != null || o.budget?.max != null
                ? o.budget.min != null && o.budget.max != null
                  ? `${formatMoneyShort(o.budget.min)} — ${formatMoneyShort(o.budget.max)}`
                  : formatMoneyShort(o.budget.max ?? o.budget.min)
                : "اعلام نشده"}
            </p>
          </div>
          <div>
            <p className="text-slate-400">دسته‌بندی</p>
            <p className="mt-1 font-medium text-slate-700 dark:text-slate-200">{o.category || "—"}</p>
          </div>
          <div>
            <p className="text-slate-400">مسئول</p>
            <p className="mt-1 font-medium text-slate-700 dark:text-slate-200">{o.owner?.name ?? "تخصیص نیافته"}</p>
          </div>
          <div>
            <p className="text-slate-400">دلیل انطباق</p>
            <p className="mt-1 font-medium text-slate-700 dark:text-slate-200">{o.match_reason || "—"}</p>
          </div>
          {!!o.skills?.length && (
            <div className="col-span-2 md:col-span-4">
              <p className="text-slate-400">مهارت‌ها</p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {o.skills.map((sk) => (
                  <Badge key={sk} tone="sky">{sk}</Badge>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* کنترل تغییر مرحله + اقدامات AI */}
        <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
          <div className="w-52">
            <Field label="تغییر مرحله">
              <Select
                value={stageTarget || o.stage}
                onChange={(e) => setStageTarget(e.target.value)}
                options={stageOptions}
                disabled={!canWriteOpportunities}
              />
            </Field>
          </div>
          {stageTarget === "lost" && (
            <div className="w-52">
              <Field label="دلیل شکست">
                <Input value={lostReason} onChange={(e) => setLostReason(e.target.value)} placeholder="مثلاً: بودجه نامناسب" />
              </Field>
            </div>
          )}
          <button
            type="button"
            className="btn-primary btn-sm"
            disabled={!canWriteOpportunities || !stageTarget || stageTarget === o.stage || busy === "stage"}
            onClick={() =>
              act("stage", () => api.opportunities.moveStage(o.id, stageTarget, lostReason), "مرحله به‌روزرسانی شد")
            }
          >
            {busy === "stage" ? "در حال ثبت…" : "اعمال مرحله"}
          </button>
          <span className="flex-1" />
          <button
            type="button"
            className="btn-secondary btn-sm"
            disabled={!canWriteOpportunities || busy === "analyze"}
            onClick={() => act("analyze", () => api.opportunities.analyze(o.id), "تحلیل و امتیازدهی AI انجام شد")}
          >
            <BrainCircuit size={15} aria-hidden />
            {busy === "analyze" ? "در حال تحلیل…" : "تحلیل مجدد AI"}
          </button>
          <button
            type="button"
            className="btn-secondary btn-sm"
            disabled={!canWriteOpportunities || busy === "gen"}
            onClick={() => act("gen", () => api.opportunities.generateProposal(o.id), "پیشنهاد جدید تولید شد")}
          >
            <FilePlus2 size={15} aria-hidden />
            {busy === "gen" ? "در حال تولید…" : "تولید پیشنهاد"}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {/* تحلیل ۱۱ فیلدی AI */}
          <SectionCard
            title="تحلیل هوشمند فرصت"
            description="تحلیل ساختاریافته AI به زبان فارسی — جدا از داده خام منبع"
          >
            {!latestAnalysis ? (
              <EmptyState
                title="هنوز تحلیلی انجام نشده است"
                description="با دکمه «تحلیل مجدد AI» تحلیل و امتیازدهی را اجرا کنید."
              />
            ) : (
              <AnalysisView analysis={latestAnalysis} />
            )}
          </SectionCard>

          {/* امتیازدهی */}
          <SectionCard title="امتیازدهی سرنخ" description="۷ بُعد وزنی با توضیح فارسی">
            {!latestScore ? (
              <EmptyState title="امتیازی ثبت نشده است" />
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-3">
                  <ScorePill score={latestScore.total_score} />
                  <StatusPill
                    label={PRIORITY_LABELS[latestScore.classification] ?? latestScore.classification}
                    tone={PRIORITY_TONES[latestScore.classification] ?? "slate"}
                  />
                  <span className="text-[11px] text-slate-400">
                    روش: {latestScore.scored_by === "ai" ? "هوش مصنوعی" : "هیوریستیک"} —{" "}
                    {formatDateTime(latestScore.created_at)}
                  </span>
                </div>
                <ul className="space-y-2.5">
                  {(latestScore.dimensions ?? []).map((d) => (
                    <li key={d.key} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-bold text-slate-700 dark:text-slate-200">
                          {d.label_fa || d.key}
                          <span className="mr-2 font-normal text-slate-400">وزن: {faNum(d.weight)}</span>
                        </span>
                        <span className="num font-bold text-slate-800 dark:text-slate-100">
                          {faNum(d.earned ?? 0)} از {faNum(d.weight)}
                          <span className="mr-1.5 font-normal text-slate-400">
                            (نمره {faNum(d.score ?? 0)}/۱۰)
                          </span>
                        </span>
                      </div>
                      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                        <div
                          className="h-full rounded-full bg-primary-500"
                          style={{ width: `${d.weight ? Math.min(100, ((d.earned ?? 0) / d.weight) * 100) : 0}%` }}
                        />
                      </div>
                      {d.explanation_fa && (
                        <p className="mt-2 text-[11px] leading-5 text-slate-500 dark:text-slate-400">
                          {d.explanation_fa}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
                {latestScore.explanation_fa && (
                  <p className="rounded-lg bg-slate-50 p-3 text-xs leading-6 text-slate-600 dark:bg-slate-800/50 dark:text-slate-300">
                    {latestScore.explanation_fa}
                  </p>
                )}
              </div>
            )}
          </SectionCard>

          {/* پیشنهادها */}
          <SectionCard title="پیشنهادهای تولیدشده" description="تأیید، ویرایش، رد و ارسال پیشنهادها (Mode A — تأیید انسانی پیش از ارسال)">
            {!o.proposals?.length ? (
              <EmptyState title="پیشنهادی تولید نشده است" description="با «تولید پیشنهاد» اولین پیش‌نویس AI را بسازید." />
            ) : (
              <div className="space-y-4">
                {o.proposals.map((p) => (
                  <article key={p.id} className="rounded-xl border border-slate-200 dark:border-slate-800">
                    <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="num font-bold text-slate-500">#{faNum(p.id)}</span>
                        <Badge tone="violet">{PROPOSAL_STYLE_LABELS[p.style] ?? p.style}</Badge>
                        <StatusPill
                          label={PROPOSAL_STATUS_LABELS[p.status] ?? p.status}
                          tone={PROPOSAL_STATUS_TONES[p.status] ?? "slate"}
                        />
                        {p.char_limit != null && (
                          <span className="num text-[11px] text-slate-400">
                            {faNum(p.content?.length ?? 0)}/{faNum(p.char_limit)} نویسه
                          </span>
                        )}
                        {p.validation_passed === false && (
                          <Badge tone="red" title={(p.validation_issues ?? []).join("؛ ")}>
                            اعتبارسنجی ناموفق
                          </Badge>
                        )}
                        {p.validation_passed === true && <Badge tone="green">اعتبارسنجی شده</Badge>}
                      </div>
                      <span className="text-[11px] text-slate-400">{formatDateTime(p.created_at)}</span>
                    </header>
                    <div className="whitespace-pre-wrap px-4 py-3 text-sm leading-7 text-slate-700 dark:text-slate-200">
                      {p.content || "(بدون متن)"}
                    </div>
                    {!!p.validation_issues?.length && (
                      <div className="border-t border-slate-200 px-4 py-2.5 text-[11px] text-rose-600 dark:border-slate-800 dark:text-rose-400">
                        مشکلات اعتبارسنجی: {p.validation_issues.join("؛ ")}
                      </div>
                    )}
                    <footer className="flex flex-wrap items-center gap-2 border-t border-slate-200 px-4 py-3 dark:border-slate-800">
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => {
                          setProposalModal(p);
                          setProposalEdit(p.content ?? "");
                        }}
                        disabled={!canApproveProposals}
                      >
                        <Sparkles size={14} aria-hidden />
                        ویرایش و تأیید
                      </button>
                      <button
                        type="button"
                        className="btn-success btn-sm"
                        disabled={!canApproveProposals || p.status === "approved" || p.status === "submitted"}
                        onClick={() =>
                          act(`appr-${p.id}`, () => api.opportunities.proposalDecision(p.id, "approve"), "پیشنهاد تأیید شد")
                        }
                      >
                        <CheckCircle2 size={14} aria-hidden />
                        تأیید بدون تغییر
                      </button>
                      <button
                        type="button"
                        className="btn-secondary btn-sm text-rose-600 dark:text-rose-400"
                        disabled={!canApproveProposals || p.status === "rejected"}
                        onClick={() => {
                          setRejectModal(p);
                          setRejectReason("");
                        }}
                      >
                        <ThumbsDown size={14} aria-hidden />
                        رد
                      </button>
                      <button
                        type="button"
                        className="btn-primary btn-sm"
                        disabled={!canSubmitProposals || p.status !== "approved" || busy === `sub-${p.id}`}
                        onClick={() => setSubmitConfirm(p)}
                        title={p.status !== "approved" ? "ابتدا باید پیشنهاد تأیید شود" : undefined}
                      >
                        <Send size={14} aria-hidden />
                        {busy === `sub-${p.id}` ? "در حال ارسال…" : "ارسال به پلتفرم"}
                      </button>
                    </footer>
                  </article>
                ))}
              </div>
            )}
          </SectionCard>

          {/* ارسال‌ها */}
          <SectionCard title="سوابق ارسال" description="هر تلاش ارسال ثبت می‌شود؛ وضعیت فقط با تأیید پلتفرم «confirmed» می‌شود" padded={false}>
            {!o.submissions?.length ? (
              <div className="p-5">
                <EmptyState title="ارسالی ثبت نشده است" />
              </div>
            ) : (
              <table className="w-full text-right text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                    <th scope="col" className="px-4 py-2.5 font-medium">شناسه</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">وضعیت</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">حالت</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">زمان</th>
                    <th scope="col" className="px-4 py-2.5 font-medium">نتیجه</th>
                  </tr>
                </thead>
                <tbody>
                  {o.submissions.map((sb) => (
                    <tr key={sb.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                      <td className="num px-4 py-2.5">#{faNum(sb.id)}</td>
                      <td className="px-4 py-2.5">
                        <StatusPill
                          label={SUBMISSION_STATUS_LABELS[sb.status] ?? sb.status}
                          tone={SUBMISSION_STATUS_TONES[sb.status] ?? "slate"}
                        />
                      </td>
                      <td className="px-4 py-2.5">{SUBMISSION_MODE_LABELS[sb.mode] ?? sb.mode}</td>
                      <td className="px-4 py-2.5 text-slate-500 dark:text-slate-400">{formatDateTime(sb.submitted_at)}</td>
                      <td className="px-4 py-2.5">
                        {sb.result_url ? (
                          <a href={sb.result_url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1">
                            <Link2 size={12} aria-hidden /> لینک نتیجه
                          </a>
                        ) : sb.error_detail ? (
                          <span className="text-rose-600 dark:text-rose-400" title={sb.error_detail}>
                            {sb.error_detail.slice(0, 60)}{sb.error_detail.length > 60 ? "…" : ""}
                          </span>
                        ) : (
                          <span className="text-slate-400">{sb.external_ref || "—"}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </SectionCard>

          {/* توضیحات خام */}
          <SectionCard title="متن اصلی آگهی (دست‌نخورده)" description="داده خام منبع — بدون تغییر توسط AI">
            {o.description_raw ? (
              <p className="whitespace-pre-wrap text-xs leading-6 text-slate-600 dark:text-slate-300">
                {o.description_raw}
              </p>
            ) : (
              <EmptyState title="متنی از منبع ذخیره نشده است" />
            )}
            {!!o.extra_source_links?.length && (
              <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
                <p className="mb-2 text-[11px] font-bold text-slate-500">لینک‌های اضافی (رکوردهای گروه‌گذاری‌شده):</p>
                <ul className="space-y-1">
                  {o.extra_source_links.map((l, i) => (
                    <li key={i}>
                      <a href={l.url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1 text-xs">
                        <ExternalLink size={12} aria-hidden />
                        {l.url}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </SectionCard>
        </div>

        {/* ستون کناری */}
        <div className="space-y-6">
          {/* کارفرما */}
          <SectionCard title="کارفرما">
            {o.customer ? (
              <div className="text-xs">
                <p className="font-bold text-slate-700 dark:text-slate-200">{o.customer.name || "بدون نام"}</p>
                {o.customer.url && (
                  <a href={o.customer.url} target="_blank" rel="noopener noreferrer" className="link mt-1 inline-flex items-center gap-1">
                    <ExternalLink size={12} aria-hidden /> پروفایل کارفرما
                  </a>
                )}
              </div>
            ) : (
              <EmptyState title="اطلاعات کارفرما ثبت نشده است" />
            )}
          </SectionCard>

          {/* تکراری‌ها */}
          <SectionCard title="کاندیدهای تکراری" description="ادغام فقط توسط مدیر یا مدیر فروش">
            {!o.duplicate_candidates?.length ? (
              <EmptyState title="کاندید تکراری یافت نشد" />
            ) : (
              <div className="space-y-3">
                <ul className="space-y-2">
                  {o.duplicate_candidates.map((d) => (
                    <li key={d.opportunity_id} className="rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800">
                      <label className="flex items-start gap-2">
                        <input
                          type="checkbox"
                          className="mt-0.5 h-4 w-4 rounded border-slate-300 text-primary-600 focus:ring-primary-500"
                          checked={mergeIds.includes(d.opportunity_id)}
                          disabled={!isSalesManager}
                          onChange={(e) =>
                            setMergeIds((prev) =>
                              e.target.checked ? [...prev, d.opportunity_id] : prev.filter((x) => x !== d.opportunity_id)
                            )
                          }
                        />
                        <span>
                          <Link href={`/opportunities/${d.opportunity_id}`} className="link font-semibold">
                            #{faNum(d.opportunity_id)}
                          </Link>
                          <span className="num mr-2 text-slate-500">شباهت: {formatPct((d.similarity ?? 0) * 100, 0)}</span>
                          <span className="mt-0.5 block text-[11px] text-slate-400">{d.reason}</span>
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  className="btn-secondary btn-sm w-full"
                  disabled={!isSalesManager || mergeIds.length === 0 || busy === "merge"}
                  onClick={() =>
                    act("merge", () => api.opportunities.merge(o.id, mergeIds), "ادغام انجام شد")
                  }
                >
                  <GitMerge size={14} aria-hidden />
                  ادغام موارد انتخاب‌شده در این رکورد
                </button>
                {o.is_duplicate && o.duplicate_of_id && (
                  <p className="text-[11px] text-amber-600 dark:text-amber-400">
                    این رکورد تکراریِ{" "}
                    <Link className="link" href={`/opportunities/${o.duplicate_of_id}`}>
                      #{faNum(o.duplicate_of_id)}
                    </Link>{" "}
                    است.
                  </p>
                )}
              </div>
            )}
          </SectionCard>

          {/* یادداشت */}
          <SectionCard title="افزودن یادداشت">
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!note.trim()) return;
                act("note", () => api.opportunities.addNote(o.id, note.trim()), "یادداشت ثبت شد").then(() =>
                  setNote("")
                );
              }}
            >
              <Textarea
                aria-label="متن یادداشت"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="یادداشت داخلی خود را بنویسید…"
                disabled={!canWriteOpportunities}
              />
              <button type="submit" className="btn-secondary btn-sm w-full" disabled={!canWriteOpportunities || !note.trim() || busy === "note"}>
                <MessageSquarePlus size={14} aria-hidden />
                ثبت یادداشت
              </button>
            </form>
          </SectionCard>

          {/* وظایف */}
          <SectionCard title="وظایف">
            <form
              className="mb-3 space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!taskTitle.trim()) return;
                act(
                  "task",
                  () => api.opportunities.addTask(o.id, taskTitle.trim(), "", taskDue ? new Date(taskDue).toISOString() : null),
                  "وظیفه ایجاد شد"
                ).then(() => {
                  setTaskTitle("");
                  setTaskDue("");
                });
              }}
            >
              <Input
                aria-label="عنوان وظیفه"
                placeholder="عنوان وظیفه…"
                value={taskTitle}
                onChange={(e) => setTaskTitle(e.target.value)}
                disabled={!canWriteOpportunities}
              />
              <Input
                aria-label="مهلت وظیفه"
                type="datetime-local"
                value={taskDue}
                onChange={(e) => setTaskDue(e.target.value)}
                disabled={!canWriteOpportunities}
              />
              <button type="submit" className="btn-secondary btn-sm w-full" disabled={!canWriteOpportunities || !taskTitle.trim() || busy === "task"}>
                <ListChecks size={14} aria-hidden />
                افزودن وظیفه
              </button>
            </form>
            {!o.tasks?.length ? (
              <EmptyState title="وظیفه‌ای ثبت نشده است" />
            ) : (
              <ul className="space-y-2">
                {o.tasks.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/50">
                    <span className={t.status === "done" ? "text-slate-400 line-through" : "text-slate-700 dark:text-slate-200"}>
                      {t.title}
                    </span>
                    <span className="shrink-0 text-[10px] text-slate-400">
                      {t.due_at ? formatDate(t.due_at) : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          {/* تاریخچه فعالیت */}
          <SectionCard title="تاریخچه فعالیت">
            {!o.activity?.length ? (
              <EmptyState title="فعالیتی ثبت نشده است" />
            ) : (
              <ol className="relative space-y-4 border-r-2 border-slate-200 pr-4 dark:border-slate-800">
                {o.activity.map((a) => (
                  <li key={a.id} className="relative">
                    <span
                      className="absolute -right-[1.32rem] top-1 h-2.5 w-2.5 rounded-full bg-primary-500 ring-2 ring-white dark:ring-slate-900"
                      aria-hidden
                    />
                    <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">{a.action}</p>
                    {a.note && <p className="mt-0.5 text-[11px] leading-5 text-slate-500 dark:text-slate-400">{a.note}</p>}
                    <p className="num mt-0.5 text-[10px] text-slate-400">{formatDateTime(a.created_at)}</p>
                  </li>
                ))}
              </ol>
            )}
          </SectionCard>
        </div>
      </div>

      {/* مودال ویرایش و تأیید پیشنهاد */}
      <Modal
        open={proposalModal !== null}
        onClose={() => setProposalModal(null)}
        title="ویرایش و تأیید پیشنهاد"
        wide
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setProposalModal(null)}>
              انصراف
            </button>
            <button
              type="button"
              className="btn-success"
              disabled={busy === "decision"}
              onClick={() => {
                if (!proposalModal) return;
                act("decision", () => api.opportunities.proposalDecision(proposalModal.id, "approve", proposalEdit), "پیشنهاد ویرایش و تأیید شد")
                  .then(() => setProposalModal(null));
              }}
            >
              {busy === "decision" ? "در حال تأیید…" : "تأیید نهایی"}
            </button>
          </>
        }
      >
        <div className="space-y-2">
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            متن ارسالی را پیش از تأیید بازبینی کنید. پس از تأیید، متن قابل تغییر نیست.
            {proposalModal?.char_limit != null && ` سقف مجاز: ${faNum(proposalModal.char_limit)} نویسه.`}
          </p>
          <Textarea
            aria-label="متن پیشنهاد"
            rows={14}
            value={proposalEdit}
            onChange={(e) => setProposalEdit(e.target.value)}
          />
        </div>
      </Modal>

      {/* مودال رد پیشنهاد */}
      <Modal
        open={rejectModal !== null}
        onClose={() => setRejectModal(null)}
        title="رد پیشنهاد"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setRejectModal(null)}>
              انصراف
            </button>
            <button
              type="button"
              className="btn-danger"
              disabled={busy === "reject"}
              onClick={() => {
                if (!rejectModal) return;
                act("reject", () => api.opportunities.proposalDecision(rejectModal.id, "reject", null, rejectReason), "پیشنهاد رد شد")
                  .then(() => setRejectModal(null));
              }}
            >
              رد پیشنهاد
            </button>
          </>
        }
      >
        <Field label="دلیل رد (برای بهبود تولید پیشنهادهای بعدی)">
          <Textarea value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="مثلاً: لحن نامناسب یا ادعای نادرست درباره سابقه" />
        </Field>
      </Modal>

      {/* تأییدیه ارسال */}
      <ConfirmDialog
        open={submitConfirm !== null}
        onClose={() => setSubmitConfirm(null)}
        title="ارسال پیشنهاد به پلتفرم"
        message="این اقدام متن پیشنهاد تأییدشده را به‌صورت واقعی روی پلتفرم منبع ثبت می‌کند و قابل بازگشت نیست. ادامه می‌دهید؟"
        confirmLabel="بله، ارسال کن"
        busy={busy !== null}
        onConfirm={() => {
          if (!submitConfirm) return;
          act(`sub-${submitConfirm.id}`, () => api.opportunities.submitProposal(submitConfirm.id), "ارسال انجام شد؛ وضعیت را در سوابق ارسال ببینید")
            .then(() => setSubmitConfirm(null));
        }}
      />
    </div>
  );
}

function AnalysisView({ analysis }: { analysis: AnalysisOut }) {
  return (
    <div className="space-y-4 text-xs leading-6">
      <div className="flex flex-wrap items-center gap-2">
        {analysis.capability_match && (
          <StatusPill
            label={CAPABILITY_MATCH_LABELS[analysis.capability_match] ?? analysis.capability_match}
            tone={CAPABILITY_MATCH_TONES[analysis.capability_match] ?? "slate"}
          />
        )}
        <Badge tone={analysis.worth_pursuing ? "green" : "red"}>
          {analysis.worth_pursuing ? "ارزش پیگیری دارد" : "پیگیری نکنید"}
        </Badge>
        <span className="num text-[11px] text-slate-400">
          اطمینان: {formatPct((analysis.confidence ?? 0) * 100, 0)}
          {analysis.model ? ` — مدل: ${analysis.model}` : ""}
        </span>
      </div>

      <AnalysisField label="۱. خلاصه پروژه" text={analysis.summary_fa} />
      <AnalysisField label="۲. نیاز واقعی کارفرما" text={analysis.real_need_fa} />
      <AnalysisField label="۳. مسئله اصلی کسب‌وکار مشتری" text={analysis.business_problem_fa} />
      <AnalysisField label="۴. راهکار پیشنهادی فایاتک" text={analysis.proposed_solution_fa} />
      <AnalysisList label="۵. خدمات مرتبط فایاتک" items={analysis.matched_services} tone="indigo" />
      <AnalysisList label="۶. فناوری‌ها و تخصص‌های موردنیاز" items={analysis.technologies} tone="sky" />
      <AnalysisList label="۷. ابهامات و اطلاعات ناقص" items={analysis.ambiguities} tone="amber" />
      <AnalysisList label="۸. ریسک‌های احتمالی" items={analysis.risks} tone="red" />
      <AnalysisList label="۹. فرصت‌های فروش مکمل" items={analysis.upsell_opportunities} tone="green" />
      <AnalysisField label="۱۰. استراتژی ورود پیشنهادی" text={analysis.entry_strategy_fa} />
      <AnalysisList label="۱۱. فرض‌های صریح AI (نه واقعیت)" items={analysis.assumptions} tone="slate" />
    </div>
  );
}

function AnalysisField({ label, text }: { label: string; text: string }) {
  if (!text) return null;
  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      <p className="mb-1 text-[11px] font-bold text-primary-600 dark:text-primary-400">{label}</p>
      <p className="whitespace-pre-wrap text-slate-600 dark:text-slate-300">{text}</p>
    </div>
  );
}

function AnalysisList({ label, items, tone }: { label: string; items: string[] | undefined; tone: "indigo" | "sky" | "amber" | "red" | "green" | "slate" }) {
  if (!items?.length) return null;
  return (
    <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      <p className="mb-2 text-[11px] font-bold text-primary-600 dark:text-primary-400">{label}</p>
      <div className="flex flex-wrap gap-1.5">
        {items.map((it, i) => (
          <Badge key={i} tone={tone}>
            {it}
          </Badge>
        ))}
      </div>
    </div>
  );
}
