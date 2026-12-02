"use client";

import { useMemo, useState } from "react";
import { Layers, Plus, Trash2, UserPlus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { KanbanBoard } from "@/components/KanbanBoard";
import { ErrorState } from "@/components/ErrorState";
import { LoadingBlock } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { Field, Input, Select } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, ApiError, type BoardColumn } from "@/lib/api";
import { faNum, formatDate } from "@/lib/format";
import { STAGE_LABELS } from "@/lib/labels";
import Link from "next/link";

export default function PipelinePage() {
  return (
    <AppShell title="پایپلاین فروش">
      <PipelineContent />
    </AppShell>
  );
}

function PipelineContent() {
  const { canWriteOpportunities, isAdmin, isSalesManager } = useAuth();
  const { toast } = useToast();
  const board = useApi(() => api.pipeline.board(), []);
  const stages = useApi(() => api.pipeline.stages(), []);
  const assignments = useApi(() => api.pipeline.assignments(), []);
  const users = useApi(() => api.auth.listUsers(), [], { enabled: isSalesManager });

  const [stageModalOpen, setStageModalOpen] = useState(false);
  const [newStageName, setNewStageName] = useState("");
  const [deleteStageId, setDeleteStageId] = useState<number | null>(null);
  const [ownerModalFor, setOwnerModalFor] = useState<BoardColumn["items"][number] | null>(null);
  const [ownerId, setOwnerId] = useState("");
  const [busy, setBusy] = useState(false);

  const totalCards = useMemo(
    () => (board.data ?? []).reduce((acc, col) => acc + (col.items?.length ?? 0), 0),
    [board.data]
  );

  async function moveCard(oppId: number, stageKey: string) {
    try {
      await api.opportunities.moveStage(oppId, stageKey);
      toast("کارت منتقل شد", "success");
      board.reload();
      assignments.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "انتقال ناموفق بود", "error");
    }
  }

  async function setOwner() {
    if (!ownerModalFor) return;
    setBusy(true);
    try {
      await api.pipeline.setOwner(ownerModalFor.id, ownerId === "" ? null : Number(ownerId));
      toast("مسئول فرصت به‌روزرسانی شد", "success");
      setOwnerModalFor(null);
      board.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "تخصیص ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <SectionCard
        title="تخته کانبان فرصت‌ها"
        description={`جابه‌جایی با منوی «انتقال به» روی هر کارت — مجموع: ${faNum(totalCards)} فرصت فعال`}
        actions={
          <div className="flex gap-2">
            {isAdmin && (
              <button type="button" className="btn-secondary btn-sm" onClick={() => setStageModalOpen(true)}>
                <Layers size={14} aria-hidden />
                مدیریت مراحل
              </button>
            )}
          </div>
        }
        padded={false}
      >
        <div className="p-4">
          {board.loading ? (
            <LoadingBlock label="در حال بارگذاری تخته…" />
          ) : board.error ? (
            <ErrorState message={board.error} onRetry={board.reload} />
          ) : !board.data?.length ? (
            <EmptyState title="مرحله‌ای تعریف نشده است" />
          ) : (
            <div className="space-y-3">
              <KanbanBoard columns={board.data} canMove={canWriteOpportunities} onMove={moveCard} />
              {isSalesManager && (
                <p className="text-[11px] text-slate-400">
                  برای تعیین مسئول هر فرصت، روی عنوان کارت کلیک کنید و از صفحه جزئیات یا دکمه زیر استفاده کنید:
                </p>
              )}
              {isSalesManager && (board.data ?? []).some((c) => c.items?.some((i) => !i.owner)) && (
                <OwnerQuickAssign
                  columns={board.data}
                  users={(users.data ?? []).map((u) => ({ value: String(u.id), label: u.full_name || u.username }))}
                  onAssigned={() => {
                    board.reload();
                    assignments.reload();
                  }}
                />
              )}
            </div>
          )}
        </div>
      </SectionCard>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {/* وظایف محوله به من */}
        <SectionCard
          title="فرصت‌های محوله به من"
          description="فرصت‌هایی که مسئول آن‌ها شما هستید (به‌جز موفق/ناموفق/بایگانی)"
        >
          {assignments.loading ? (
            <LoadingBlock />
          ) : assignments.error ? (
            <ErrorState message={assignments.error} onRetry={assignments.reload} />
          ) : !assignments.data?.length ? (
            <EmptyState title="فرصتی به شما تخصیص نیافته است" />
          ) : (
            <ul className="space-y-2">
              {assignments.data.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2.5 text-xs dark:border-slate-800">
                  <Link href={`/opportunities/${a.id}`} className="link min-w-0 flex-1 truncate font-semibold">
                    {a.title}
                  </Link>
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="num rounded-full bg-slate-100 px-2 py-0.5 font-bold dark:bg-slate-800">
                      {a.score != null ? faNum(Math.round(a.score)) : "—"}
                    </span>
                    <span className="text-slate-400">{STAGE_LABELS[a.stage] ?? a.stage}</span>
                    {a.follow_up_at && (
                      <span className="text-amber-600 dark:text-amber-400">پیگیری: {formatDate(a.follow_up_at)}</span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        {/* مراحل */}
        <SectionCard title="مراحل پایپلاین" description="مراحل سیستمی قابل حذف نیستند">
          {stages.loading ? (
            <LoadingBlock />
          ) : stages.error ? (
            <ErrorState message={stages.error} onRetry={stages.reload} />
          ) : (
            <ul className="space-y-2">
              {(stages.data ?? []).map((s) => (
                <li key={s.id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/50">
                  <span className="flex items-center gap-2">
                    <span className="num text-slate-400">{faNum(s.order)}</span>
                    <span className="font-bold text-slate-700 dark:text-slate-200">{s.name_fa}</span>
                    <span className="num text-[10px] text-slate-400">({s.key})</span>
                  </span>
                  <span className="flex items-center gap-2">
                    {s.is_won && <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300">موفق</span>}
                    {s.is_lost && <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-700 dark:bg-rose-900/40 dark:text-rose-300">ناموفق</span>}
                    {s.is_system && <span className="text-[10px] text-slate-400">سیستمی</span>}
                    {isAdmin && !s.is_system && (
                      <button
                        type="button"
                        aria-label={`حذف مرحله ${s.name_fa}`}
                        className="rounded-md p-1 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                        onClick={() => setDeleteStageId(s.id)}
                      >
                        <Trash2 size={13} aria-hidden />
                      </button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>

      {/* افزودن مرحله */}
      <Modal
        open={stageModalOpen}
        onClose={() => setStageModalOpen(false)}
        title="افزودن مرحله سفارشی"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setStageModalOpen(false)}>
              انصراف
            </button>
            <button
              type="button"
              className="btn-primary"
              disabled={!newStageName.trim() || busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await api.pipeline.createStage(newStageName.trim());
                  toast("مرحله جدید افزوده شد", "success");
                  setNewStageName("");
                  setStageModalOpen(false);
                  stages.reload();
                  board.reload();
                } catch (err) {
                  toast(err instanceof ApiError ? err.detail : "افزودن مرحله ناموفق بود", "error");
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Plus size={14} aria-hidden />
              افزودن مرحله
            </button>
          </>
        }
      >
        <Field label="نام فارسی مرحله" required>
          <Input value={newStageName} onChange={(e) => setNewStageName(e.target.value)} placeholder="مثلاً: در انتظار پیش‌فاکتور" />
        </Field>
      </Modal>

      {/* حذف مرحله */}
      <ConfirmDialog
        open={deleteStageId !== null}
        onClose={() => setDeleteStageId(null)}
        title="حذف مرحله"
        message="فقط مراحل سفارشی بدون فرصت فعال قابل حذف‌اند. در صورت وجود فرصت در مرحله، ابتدا آن‌ها را منتقل کنید."
        confirmLabel="حذف کن"
        danger
        busy={busy}
        onConfirm={async () => {
          if (deleteStageId === null) return;
          setBusy(true);
          try {
            await api.pipeline.deleteStage(deleteStageId);
            toast("مرحله حذف شد", "success");
            setDeleteStageId(null);
            stages.reload();
            board.reload();
          } catch (err) {
            toast(err instanceof ApiError ? err.detail : "حذف مرحله ناموفق بود", "error");
          } finally {
            setBusy(false);
          }
        }}
      />

      {/* تعیین مسئول از کارت */}
      <Modal
        open={ownerModalFor !== null}
        onClose={() => setOwnerModalFor(null)}
        title="تعیین مسئول فرصت"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setOwnerModalFor(null)}>
              انصراف
            </button>
            <button type="button" className="btn-primary" onClick={setOwner} disabled={busy}>
              {busy ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">{ownerModalFor?.title}</p>
        <Field label="مسئول">
          <Select
            value={ownerId}
            onChange={(e) => setOwnerId(e.target.value)}
            options={[
              { value: "", label: "بدون مسئول" },
              ...(users.data ?? []).map((u) => ({ value: String(u.id), label: u.full_name || u.username })),
            ]}
          />
        </Field>
      </Modal>
    </div>
  );
}

/** تخصیص سریع مسئول به فرصت‌های بدون صاحب */
function OwnerQuickAssign({
  columns,
  users,
  onAssigned,
}: {
  columns: BoardColumn[];
  users: Array<{ value: string; label: string }>;
  onAssigned: () => void;
}) {
  const { toast } = useToast();
  const unassigned = columns.flatMap((c) => c.items ?? []).filter((i) => !i.owner);
  const [oppId, setOppId] = useState("");
  const [ownerId, setOwnerId] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <div className="flex flex-wrap items-end gap-2 rounded-lg border border-dashed border-primary-300 bg-primary-50/40 p-3 dark:border-primary-800 dark:bg-primary-950/20">
      <span className="flex items-center gap-1 text-[11px] font-bold text-primary-700 dark:text-primary-300">
        <UserPlus size={13} aria-hidden />
        تخصیص سریع ({faNum(unassigned.length)} فرصت بدون مسئول):
      </span>
      <div className="w-64">
        <Select
          aria-label="انتخاب فرصت"
          value={oppId}
          onChange={(e) => setOppId(e.target.value)}
          options={[
            { value: "", label: "انتخاب فرصت…" },
            ...unassigned.map((u) => ({ value: String(u.id), label: `#${u.id} — ${u.title.slice(0, 40)}` })),
          ]}
        />
      </div>
      <div className="w-48">
        <Select
          aria-label="انتخاب مسئول"
          value={ownerId}
          onChange={(e) => setOwnerId(e.target.value)}
          options={[{ value: "", label: "انتخاب کاربر…" }, ...users]}
        />
      </div>
      <button
        type="button"
        className="btn-primary btn-sm"
        disabled={!oppId || !ownerId || busy}
        onClick={async () => {
          setBusy(true);
          try {
            await api.pipeline.setOwner(Number(oppId), Number(ownerId));
            toast("مسئول تعیین شد", "success");
            setOppId("");
            setOwnerId("");
            onAssigned();
          } catch (err) {
            toast(err instanceof ApiError ? err.detail : "تخصیص ناموفق بود", "error");
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? "در حال تخصیص…" : "تخصیص"}
      </button>
    </div>
  );
}
