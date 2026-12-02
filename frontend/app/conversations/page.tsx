"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Bot, Hand, MessagesSquare, UserRound } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { ErrorState } from "@/components/ErrorState";
import { TableSkeleton } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { Badge, StatusPill } from "@/components/Badge";
import { ScorePill } from "@/components/ScorePill";
import { Checkbox, Select } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { api, type ConversationListItem } from "@/lib/api";
import { faNum, formatRelative } from "@/lib/format";
import {
  CONVERSATION_STATUS_LABELS,
  INTENT_LABELS,
  MESSAGE_DIRECTION_LABELS,
  NEGOTIATION_STAGE_LABELS,
} from "@/lib/labels";

export default function ConversationsPage() {
  return (
    <AppShell title="مکالمات با مشتریان">
      <ConversationsContent />
    </AppShell>
  );
}

function ConversationsContent() {
  const router = useRouter();
  const [takeover, setTakeover] = useState("");
  const [assignedToMe, setAssignedToMe] = useState(false);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const list = useApi(
    () =>
      api.conversations.list({
        takeover: takeover === "" ? undefined : takeover === "true",
        assigned_to_me: assignedToMe || undefined,
        page,
        page_size: pageSize,
      }),
    [takeover, assignedToMe, page]
  );

  return (
    <div className="space-y-4">
      <SectionCard
        title="فیلترها"
        description="مکالمات AI با مشتریان؛ در هر لحظه می‌توانید کنترل را در دست بگیرید (takeover)."
        actions={
          <span className="num text-xs text-slate-500 dark:text-slate-400">
            {list.data ? `${faNum(list.data.total)} مکالمه` : ""}
          </span>
        }
      >
        <div className="flex flex-wrap items-center gap-5">
          <div className="w-56">
            <Select
              aria-label="فیلتر کنترل انسانی"
              value={takeover}
              onChange={(e) => {
                setTakeover(e.target.value);
                setPage(1);
              }}
              options={[
                { value: "", label: "همه مکالمات" },
                { value: "true", label: "فقط با کنترل انسانی" },
                { value: "false", label: "فقط تحت کنترل AI" },
              ]}
            />
          </div>
          <Checkbox
            checked={assignedToMe}
            onChange={(v) => {
              setAssignedToMe(v);
              setPage(1);
            }}
            label="فقط موارد محوله به من"
          />
        </div>
      </SectionCard>

      {list.loading ? (
        <SectionCard padded={false}>
          <TableSkeleton rows={6} cols={5} />
        </SectionCard>
      ) : list.error ? (
        <ErrorState message={list.error} onRetry={list.reload} />
      ) : !list.data?.items?.length ? (
        <EmptyState
          title="مکالمه‌ای یافت نشد"
          description="پس از ارسال پیشنهادها و دریافت پاسخ مشتری، مکالمات اینجا نمایش داده می‌شوند."
          icon={<MessagesSquare size={40} strokeWidth={1.25} aria-hidden />}
        />
      ) : (
        <>
          <ul className="space-y-3">
            {list.data.items.map((c: ConversationListItem) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => router.push(`/conversations/${c.id}`)}
                  className="card w-full p-4 text-right transition-colors hover:border-primary-300 focus-visible:ring-2 focus-visible:ring-primary-500 dark:hover:border-primary-700"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="num text-[11px] text-slate-400">#{faNum(c.id)}</span>
                        {c.human_takeover ? (
                          <Badge tone="orange">
                            <Hand size={11} aria-hidden /> کنترل انسانی
                          </Badge>
                        ) : (
                          <Badge tone="sky">
                            <Bot size={11} aria-hidden /> تحت کنترل AI
                          </Badge>
                        )}
                        <StatusPill
                          label={NEGOTIATION_STAGE_LABELS[c.negotiation_stage] ?? c.negotiation_stage}
                          tone={c.negotiation_stage === "closed" ? "slate" : "indigo"}
                        />
                        <StatusPill
                          label={CONVERSATION_STATUS_LABELS[c.status] ?? c.status}
                          tone={c.status === "active" ? "green" : "slate"}
                        />
                        {c.assigned_to && (
                          <span className="flex items-center gap-1 text-[11px] text-slate-400">
                            <UserRound size={11} aria-hidden />
                            {c.assigned_to.name}
                          </span>
                        )}
                      </div>
                      {c.opportunity && (
                        <p className="mt-2 truncate text-sm font-bold text-slate-800 dark:text-slate-100">
                          {c.opportunity.title}
                        </p>
                      )}
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        منبع: {c.source?.name_fa || c.source?.key || "—"}
                      </p>
                      {c.last_message && (
                        <p className="mt-2 line-clamp-1 text-xs text-slate-500 dark:text-slate-400">
                          <span className="font-semibold">
                            {MESSAGE_DIRECTION_LABELS[c.last_message.direction] ?? c.last_message.direction}:
                          </span>{" "}
                          {c.last_message.content}
                        </p>
                      )}
                      {!!c.pending_questions?.length && (
                        <p className="mt-1.5 text-[11px] text-amber-600 dark:text-amber-400">
                          {faNum(c.pending_questions.length)} سؤال بی‌پاسخ در انتظار
                        </p>
                      )}
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-2">
                      {c.opportunity && <ScorePill score={c.opportunity.score} />}
                      <span className="text-[10px] text-slate-400">
                        {c.last_message_at ? formatRelative(c.last_message_at) : "—"}
                      </span>
                      {c.last_message?.intent && (
                        <Badge tone="violet">{INTENT_LABELS[c.last_message.intent] ?? c.last_message.intent}</Badge>
                      )}
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
          <nav className="flex items-center justify-center gap-2 text-xs" aria-label="صفحه‌بندی">
            <button type="button" className="btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              قبلی
            </button>
            <span className="num text-slate-500">صفحه {faNum(page)}</span>
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={(list.data.items.length ?? 0) < pageSize}
              onClick={() => setPage((p) => p + 1)}
            >
              بعدی
            </button>
          </nav>
        </>
      )}
    </div>
  );
}
