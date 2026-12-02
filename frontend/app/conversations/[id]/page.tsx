"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Hand,
  Send,
  Sparkles,
  UnlockKeyhole,
  UserRound,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { ScorePill } from "@/components/ScorePill";
import { ErrorState } from "@/components/ErrorState";
import { LoadingBlock } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { useToast } from "@/components/Toast";
import { Select, Textarea } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, ApiError, type MessageOut } from "@/lib/api";
import { faNum, formatDateTime, formatPct } from "@/lib/format";
import {
  CONVERSATION_STATUS_LABELS,
  ESCALATION_STATUS_LABELS,
  ESCALATION_STATUS_TONES,
  INTENT_LABELS,
  MESSAGE_DIRECTION_LABELS,
  NEGOTIATION_STAGE_LABELS,
  STAGE_LABELS,
  SUGGESTED_ACTION_LABELS,
  URGENCY_LABELS,
  URGENCY_TONES,
} from "@/lib/labels";

export default function ConversationDetailPage() {
  const params = useParams<{ id: string }>();
  return (
    <AppShell title="جزئیات مکالمه">
      <ConversationContent id={params.id} />
    </AppShell>
  );
}

function ConversationContent({ id }: { id: string }) {
  const { user, isSalesManager } = useAuth();
  const { toast } = useToast();
  const detail = useApi(() => api.conversations.get(id), [id]);
  const users = useApi(() => api.auth.listUsers(), [], { enabled: isSalesManager });
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [assigneeId, setAssigneeId] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (detail.data?.assigned_to?.id) setAssigneeId(String(detail.data.assigned_to.id));
  }, [detail.data]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [detail.data?.messages?.length]);

  async function act(key: string, fn: () => Promise<unknown>, msg: string) {
    setBusy(key);
    try {
      await fn();
      toast(msg, "success");
      detail.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  if (detail.loading) return <LoadingBlock label="در حال بارگذاری مکالمه…" />;
  if (detail.error || !detail.data) {
    return <ErrorState message={detail.error ?? "مکالمه یافت نشد"} onRetry={detail.reload} />;
  }

  const c = detail.data;

  return (
    <div className="space-y-4">
      <Link href="/conversations" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-primary-600 dark:text-slate-400">
        <ArrowRight size={14} aria-hidden />
        بازگشت به مکالمات
      </Link>

      {/* سربرگ + اقدامات */}
      <div className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="num text-xs text-slate-400">مکالمه #{faNum(c.id)}</span>
              {c.human_takeover ? (
                <Badge tone="orange"><Hand size={11} aria-hidden /> کنترل انسانی فعال</Badge>
              ) : (
                <Badge tone="sky"><Bot size={11} aria-hidden /> AI پاسخ می‌دهد</Badge>
              )}
              <StatusPill
                label={NEGOTIATION_STAGE_LABELS[c.negotiation_stage] ?? c.negotiation_stage}
                tone="indigo"
              />
              <StatusPill
                label={CONVERSATION_STATUS_LABELS[c.status] ?? c.status}
                tone={c.status === "active" ? "green" : "slate"}
              />
            </div>
            {c.opportunity_context ? (
              <div className="mt-2">
                <Link href={`/opportunities/${c.opportunity_context.id}`} className="link text-sm font-bold">
                  {c.opportunity_context.title}
                </Link>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                  <ScorePill score={c.opportunity_context.score} />
                  <span>مرحله: {STAGE_LABELS[c.opportunity_context.stage] ?? c.opportunity_context.stage}</span>
                  {c.opportunity_context.url && (
                    <a href={c.opportunity_context.url} target="_blank" rel="noopener noreferrer" className="link">
                      لینک منبع
                    </a>
                  )}
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-400">بدون فرصت مرتبط</p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {c.human_takeover ? (
              <button
                type="button"
                className="btn-secondary btn-sm"
                disabled={busy === "release"}
                onClick={() => act("release", () => api.conversations.release(c.id), "کنترل به AI بازگشت")}
              >
                <UnlockKeyhole size={14} aria-hidden />
                آزادسازی کنترل (بازگشت به AI)
              </button>
            ) : (
              <button
                type="button"
                className="btn-primary btn-sm"
                disabled={busy === "takeover"}
                onClick={() => act("takeover", () => api.conversations.takeover(c.id), "کنترل مکالمه را در دست گرفتید")}
              >
                <Hand size={14} aria-hidden />
                در دست گرفتن کنترل
              </button>
            )}
            {isSalesManager && (
              <div className="flex items-center gap-2">
                <Select
                  aria-label="تخصیص به کاربر"
                  className="w-40 text-xs"
                  value={assigneeId}
                  onChange={(e) => setAssigneeId(e.target.value)}
                  options={[
                    { value: "", label: "تخصیص به…" },
                    ...(users.data ?? []).map((u) => ({
                      value: String(u.id),
                      label: u.full_name || u.username,
                    })),
                  ]}
                />
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  disabled={!assigneeId || busy === "assign"}
                  onClick={() =>
                    act("assign", () => api.conversations.assign(c.id, Number(assigneeId)), "مکالمه تخصیص یافت")
                  }
                >
                  <UserRound size={14} aria-hidden />
                  تخصیص
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* رشته پیام‌ها */}
        <div className="space-y-4 xl:col-span-2">
          <SectionCard title="رشته پیام‌ها" description="پیام‌های دریافتی از مشتری، پاسخ‌های AI و پیام‌های انسانی">
            {!c.messages?.length ? (
              <EmptyState title="هنوز پیامی رد و بدل نشده است" />
            ) : (
              <ol className="space-y-3">
                {c.messages.map((m: MessageOut) => (
                  <MessageBubble key={m.id} m={m} />
                ))}
              </ol>
            )}
            <div ref={bottomRef} />
          </SectionCard>

          {/* پاسخ انسانی */}
          <SectionCard
            title={c.human_takeover ? "پاسخ انسانی (کنترل با شماست)" : "ارسال پیام به مشتری"}
            description="پاسخ‌های شما به نام تیم فروش ارسال می‌شود؛ AI هرگز وانمود نمی‌کند که انسان است."
          >
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!reply.trim()) return;
                act("reply", () => api.conversations.sendMessage(c.id, reply.trim()), "پیام شما ثبت و ارسال شد").then(
                  () => setReply("")
                );
              }}
            >
              <Textarea
                aria-label="متن پاسخ"
                rows={4}
                value={reply}
                onChange={(e) => setReply(e.target.value)}
                placeholder="متن پاسخ خود را بنویسید…"
              />
              <div className="flex justify-end">
                <button type="submit" className="btn-primary" disabled={!reply.trim() || busy === "reply"}>
                  <Send size={15} aria-hidden />
                  {busy === "reply" ? "در حال ارسال…" : "ارسال پیام"}
                </button>
              </div>
            </form>
          </SectionCard>
        </div>

        {/* ستون کناری */}
        <div className="space-y-6">
          <SectionCard title="اطلاعات مکالمه">
            <dl className="space-y-2 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">منبع</dt>
                <dd className="font-medium text-slate-700 dark:text-slate-200">{c.source?.name_fa || c.source?.key}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">شناسه خارجی</dt>
                <dd className="num font-medium text-slate-700 dark:text-slate-200">{c.external_ref || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">مسئول</dt>
                <dd className="font-medium text-slate-700 dark:text-slate-200">{c.assigned_to?.name ?? "تخصیص نیافته"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">آخرین پیام</dt>
                <dd className="font-medium text-slate-700 dark:text-slate-200">{formatDateTime(c.last_message_at)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-400">پاسخ خودکار AI</dt>
                <dd className="font-medium text-slate-700 dark:text-slate-200">{c.ai_enabled ? "فعال" : "غیرفعال"}</dd>
              </div>
            </dl>
          </SectionCard>

          {/* ارجاعات */}
          <SectionCard title="ارجاعات (Escalations)">
            {!c.escalations?.length ? (
              <EmptyState title="ارجاعی ثبت نشده است" />
            ) : (
              <ul className="space-y-3">
                {c.escalations.map((e) => (
                  <li key={e.id} className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-bold text-slate-700 dark:text-slate-200">
                        <AlertTriangle size={13} className="text-amber-500" aria-hidden />
                        {e.reason || "ارجاع"}
                      </span>
                      <StatusPill
                        label={ESCALATION_STATUS_LABELS[e.status] ?? e.status}
                        tone={ESCALATION_STATUS_TONES[e.status] ?? "slate"}
                      />
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">{formatDateTime(e.created_at)}</p>
                    {e.suggested_response && (
                      <p className="mt-1.5 leading-5 text-slate-500 dark:text-slate-400">{e.suggested_response}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          {!!c.pending_questions?.length && (
            <SectionCard title="سؤالات بی‌پاسخ">
              <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                {c.pending_questions.map((pq, i) => (
                  <li key={i}>• {pq}</li>
                ))}
              </ul>
            </SectionCard>
          )}
        </div>
      </div>
    </div>
  );

  function MessageBubble({ m }: { m: MessageOut }) {
    const dir = m.direction;
    const isCustomer = dir === "inbound";
    const isDraft = dir === "draft_ai";
    const alignment = isCustomer ? "items-start" : "items-end";
    const bubbleTone = isDraft
      ? "border-dashed border-violet-300 bg-violet-50 text-violet-900 dark:border-violet-700 dark:bg-violet-950/40 dark:text-violet-200"
      : isCustomer
        ? "border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
        : dir === "outbound_ai"
          ? "border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-900 dark:bg-sky-950/40 dark:text-sky-200"
          : "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200";
    return (
      <li className={`flex flex-col ${alignment}`}>
        <div className={`max-w-[85%] rounded-xl border px-4 py-3 ${bubbleTone}`}>
          <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[10px] opacity-80">
            <span className="font-bold">{MESSAGE_DIRECTION_LABELS[dir] ?? dir}</span>
            {m.author_label && <span>{m.author_label}</span>}
            {m.intent && <Badge tone="violet">{INTENT_LABELS[m.intent] ?? m.intent}</Badge>}
            {m.intent && m.intent_confidence > 0 && (
              <span className="num">اطمینان: {formatPct(m.intent_confidence * 100, 0)}</span>
            )}
            {m.suggested_action && m.suggested_action !== "none" && (
              <Badge tone="amber">{SUGGESTED_ACTION_LABELS[m.suggested_action] ?? m.suggested_action}</Badge>
            )}
            <span className="num">{formatDateTime(m.sent_at ?? m.created_at)}</span>
          </div>
          <p className="whitespace-pre-wrap text-sm leading-7">{m.content}</p>
        </div>
        {isDraft && m.status !== "processed" && (
          <div className="mt-1.5 flex items-center gap-2">
            <button
              type="button"
              className="btn-primary btn-sm"
              disabled={busy === `draft-${m.id}`}
              onClick={() =>
                act(`draft-${m.id}`, () => api.conversations.sendDraft(c.id, m.id), "پیش‌نویس AI ارسال شد")
              }
              title="پیش‌نویس پس از تأیید شما ارسال می‌شود"
            >
              <Sparkles size={13} aria-hidden />
              {busy === `draft-${m.id}` ? "در حال ارسال…" : "تأیید و ارسال این پیش‌نویس"}
            </button>
            <span className="text-[10px] text-slate-400">
              {c.human_takeover ? "به‌عنوان پیام شما ارسال می‌شود" : "به‌عنوان پاسخ AI ارسال می‌شود"}
            </span>
          </div>
        )}
      </li>
    );
  }
}
