"use client";

import { useMemo, useState } from "react";
import {
  Archive,
  Bot,
  Briefcase,
  Check,
  CheckCircle2,
  Circle,
  FolderKanban,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton, LoadingBlock } from "@/components/Loading";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { Field, Input, Select, Textarea } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, type AgentTask, type ProjectDetail, type ProjectSummary } from "@/lib/api";
import { faNum, formatDateTime, formatIRR } from "@/lib/format";
import {
  AGENT_TASK_STATUS_LABELS,
  AGENT_TASK_STATUS_TONES,
  PROJECT_DELIVERY_MODE_LABELS,
  PROJECT_STATUS_LABELS,
  PROJECT_STATUS_TONES,
  STAGE_LABELS,
} from "@/lib/labels";

const ADVANCE_LABEL: Record<string, string> = {
  intake: "بریف را آماده کن",
  briefing: "شروع تحویل",
  in_delivery: "بفرست برای بازبینی",
  in_review: "تحویل به مشتری",
};

export default function ProjectsPage() {
  return (
    <AppShell title="پروژه‌ها">
      <ProjectsContent />
    </AppShell>
  );
}

function ProjectsContent() {
  const { loading: authLoading, isAdmin, canReadProjects, canManageProjects, canDispatchAgent } = useAuth();
  const toast = useToast();
  const [statusFilter, setStatusFilter] = useState("");
  const projects = useApi(() => api.projects.list(statusFilter || undefined), [statusFilter]);

  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<number | null>(null);

  if (authLoading) return <LoadingBlock label="در حال بررسی دسترسی…" />;
  if (!canReadProjects) {
    return (
      <EmptyState
        icon={<ShieldAlert size={36} strokeWidth={1.5} aria-hidden />}
        title="دسترسی ندارید"
        description="پروژه‌ها فقط برای مدیر، مدیر فروش و کارشناس فروش در دسترس است."
      />
    );
  }

  const rows = projects.data ?? [];

  return (
    <>
      <SectionCard
        title="پروژه‌های در حال اجرا و تحویل"
        description="فرصت‌های برنده‌شده اینجا به پروژه تبدیل می‌شوند؛ اسکوپ توافقی، اقلام قابل‌تحویل و مایلستون‌ها تا تحویل نهایی پیگیری می‌شوند."
        actions={
          <div className="flex items-center gap-2">
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              options={[
                { value: "", label: "همه وضعیت‌ها" },
                ...Object.entries(PROJECT_STATUS_LABELS).map(([value, label]) => ({ value, label })),
              ]}
            />
            {canManageProjects && (
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setCreateOpen(true)}>
                <Plus size={14} aria-hidden className="ml-1" />
                پروژه جدید
              </button>
            )}
          </div>
        }
      >
        {projects.loading ? (
          <div className="p-5">
            <CardSkeleton count={3} />
          </div>
        ) : projects.error ? (
          <div className="p-5">
            <ErrorState message={projects.error} onRetry={projects.reload} />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<FolderKanban size={34} strokeWidth={1.5} aria-hidden />}
              title="هنوز پروژه‌ای ساخته نشده"
              description="از یک فرصت برنده‌شده یا به‌صورت دستی، اولین پروژه را ایجاد کنید."
            />
          </div>
        ) : (
          <ul className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-3">
            {rows.map((p) => (
              <ProjectCard key={p.id} p={p} onOpen={() => setDetailId(p.id)} />
            ))}
          </ul>
        )}
      </SectionCard>

      <CreateProjectModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={() => {
          setCreateOpen(false);
          projects.reload();
          toast.success("پروژه ساخته شد");
        }}
      />

      {detailId !== null && (
        <ProjectDetailModal
          id={detailId}
          canWrite={canManageProjects}
          isAdmin={isAdmin}
          canDispatchAgent={canDispatchAgent}
          onClose={() => setDetailId(null)}
          onChanged={projects.reload}
        />
      )}
    </>
  );
}

function ProjectCard({ p, onOpen }: { p: ProjectSummary; onOpen: () => void }) {
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="card flex h-full w-full flex-col gap-2 p-4 text-right transition-shadow hover:shadow-md"
      >
        <div className="flex items-start justify-between gap-2">
          <span className="num text-[11px] font-semibold text-slate-400">{p.code}</span>
          <StatusPill label={PROJECT_STATUS_LABELS[p.status] ?? p.status} tone={PROJECT_STATUS_TONES[p.status] ?? "slate"} />
        </div>
        <p className="line-clamp-2 text-sm font-bold text-slate-800 dark:text-slate-100">{p.title}</p>
        <div className="mt-auto flex items-center justify-between gap-2 pt-2 text-[11px] text-slate-500 dark:text-slate-400">
          <span>{p.price ? formatIRR(p.price) : "بدون قیمت"}</span>
          <span className="num">
            مایلستون: {faNum(p.milestones_done)}/{faNum(p.milestone_count)}
          </span>
        </div>
        {p.owner && <p className="truncate text-[11px] text-slate-400">مسئول: {p.owner.name}</p>}
      </button>
    </li>
  );
}

function CreateProjectModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const toast = useToast();
  const [tab, setTab] = useState<"from_opp" | "manual">("from_opp");
  const [busy, setBusy] = useState(false);

  // from opportunity
  const opps = useApi(() => api.opportunities.list({ page_size: 100 }), [open], { enabled: open });
  const [oppId, setOppId] = useState("");

  // manual
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [price, setPrice] = useState("");

  const wonCount = useMemo(
    () => (opps.data?.items ?? []).filter((o) => o.stage === "won").length,
    [opps.data]
  );

  async function submit() {
    setBusy(true);
    try {
      if (tab === "from_opp") {
        if (!oppId) {
          toast.error("یک فرصت انتخاب کنید");
          setBusy(false);
          return;
        }
        await api.projects.createFromOpportunity({ opportunity_id: Number(oppId) });
      } else {
        if (!title.trim()) {
          toast.error("عنوان پروژه الزامی است");
          setBusy(false);
          return;
        }
        await api.projects.create({
          title: title.trim(),
          summary: summary.trim(),
          price: price ? Number(price) : null,
        });
      }
      setTitle(""); setSummary(""); setPrice(""); setOppId("");
      onCreated();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در ساخت پروژه");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="پروژه جدید"
      footer={
        <>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>انصراف</button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => void submit()} disabled={busy}>
            {busy ? "در حال ساخت…" : "ساخت پروژه"}
          </button>
        </>
      }
    >
      <div className="mb-4 grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1 text-xs font-semibold dark:bg-slate-800/70">
        {([
          { k: "from_opp", label: "از یک فرصت" },
          { k: "manual", label: "ایجاد دستی" },
        ] as const).map((t) => (
          <button
            key={t.k}
            type="button"
            onClick={() => setTab(t.k)}
            className={`rounded-lg px-2 py-2 transition-colors ${
              tab === t.k
                ? "bg-white text-indigo-700 shadow-sm dark:bg-slate-950 dark:text-indigo-300"
                : "text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "from_opp" ? (
        <div className="space-y-3">
          <Field
            label="انتخاب فرصت"
            hint={
              opps.loading
                ? "در حال بارگذاری فرصت‌ها…"
                : `${faNum(opps.data?.items.length ?? 0)} فرصت — ${faNum(wonCount)} مورد برنده‌شده. اسکوپ از آخرین پروپوزال این فرصت برداشته می‌شود.`
            }
          >
            <Select
              value={oppId}
              onChange={(e) => setOppId(e.target.value)}
              options={[
                { value: "", label: "— انتخاب کنید —" },
                ...(opps.data?.items ?? []).map((o) => ({
                  value: String(o.id),
                  label: `${o.title} · ${STAGE_LABELS[o.stage] ?? o.stage}${o.stage === "won" ? " ✓" : ""}`,
                })),
              ]}
            />
          </Field>
        </div>
      ) : (
        <div className="space-y-3">
          <Field label="عنوان پروژه" required>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="مثلاً: طراحی سایت فروشگاهی" />
          </Field>
          <Field label="اسکوپ / خلاصه">
            <Textarea rows={4} value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="شرح توافقی کار…" />
          </Field>
          <Field label="قیمت (ریال)">
            <Input type="number" dir="ltr" className="num" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="0" />
          </Field>
        </div>
      )}
    </Modal>
  );
}

function ProjectDetailModal({
  id,
  canWrite,
  isAdmin,
  canDispatchAgent,
  onClose,
  onChanged,
}: {
  id: number;
  canWrite: boolean;
  isAdmin: boolean;
  canDispatchAgent: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const toast = useToast();
  const detail = useApi(() => api.projects.get(id), [id]);
  const [busy, setBusy] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);

  const [newDeliv, setNewDeliv] = useState({ title: "", note: "" });
  const [newMile, setNewMile] = useState({ title: "", due: "" });

  const p = detail.data;

  async function mutate(next: Partial<ProjectDetail>, okMsg: string) {
    if (!p) return;
    setBusy(true);
    try {
      await api.projects.update(p.id, next as Parameters<typeof api.projects.update>[1]);
      await detail.reload();
      onChanged();
      if (okMsg) toast.success(okMsg);
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در ذخیره");
    } finally {
      setBusy(false);
    }
  }

  async function advance() {
    if (!p) return;
    setBusy(true);
    try {
      await api.projects.advance(p.id);
      await detail.reload();
      onChanged();
      toast.success("وضعیت پروژه به‌روزرسانی شد");
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در تغییر وضعیت");
    } finally {
      setBusy(false);
    }
  }

  async function doArchive() {
    if (!p) return;
    setBusy(true);
    try {
      await api.projects.archive(p.id);
      toast.success("پروژه بایگانی شد");
      setConfirmArchive(false);
      onChanged();
      onClose();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در بایگانی");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} title={p ? `${p.code} — ${p.title}` : "پروژه"} wide>
      {detail.loading ? (
        <LoadingBlock label="در حال بارگذاری پروژه…" />
      ) : detail.error ? (
        <ErrorState message={detail.error} onRetry={detail.reload} />
      ) : !p ? null : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill label={PROJECT_STATUS_LABELS[p.status] ?? p.status} tone={PROJECT_STATUS_TONES[p.status] ?? "slate"} />
            <Badge tone="slate">
              <Briefcase size={12} aria-hidden className="ml-1" />
              {PROJECT_DELIVERY_MODE_LABELS[p.delivery_mode] ?? p.delivery_mode}
            </Badge>
            {p.price != null && <Badge tone="green">{formatIRR(p.price)}</Badge>}
            {p.owner && <span className="text-[11px] text-slate-500 dark:text-slate-400">مسئول: {p.owner.name}</span>}
          </div>

          <div>
            <p className="label">اسکوپ / بریف</p>
            {canWrite ? (
              <Textarea
                rows={4}
                defaultValue={p.summary}
                onBlur={(e) => {
                  const v = e.target.value;
                  if (v !== p.summary) void mutate({ summary: v }, "اسکوپ ذخیره شد");
                }}
              />
            ) : (
              <p className="whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">{p.summary || "—"}</p>
            )}
          </div>

          {/* deliverables */}
          <div>
            <p className="label">اقلام قابل‌تحویل</p>
            <ul className="mb-2 space-y-1">
              {(p.deliverables ?? []).map((d, i) => (
                <li key={i} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-1.5 text-sm dark:bg-slate-800/60">
                  <span>
                    <span className="font-medium">{d.title}</span>
                    {d.note && <span className="mr-2 text-xs text-slate-400">— {d.note}</span>}
                  </span>
                  {canWrite && (
                    <button type="button" className="text-slate-400 hover:text-rose-500" aria-label="حذف"
                      onClick={() => void mutate({ deliverables: p.deliverables.filter((_, j) => j !== i) }, "")}>
                      <Trash2 size={14} aria-hidden />
                    </button>
                  )}
                </li>
              ))}
              {(p.deliverables ?? []).length === 0 && <li className="text-xs text-slate-400">موردی ثبت نشده.</li>}
            </ul>
            {canWrite && (
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-[10rem] flex-1">
                  <Input placeholder="عنوان قلم" value={newDeliv.title} onChange={(e) => setNewDeliv({ ...newDeliv, title: e.target.value })} />
                </div>
                <div className="min-w-[10rem] flex-1">
                  <Input placeholder="توضیح (اختیاری)" value={newDeliv.note} onChange={(e) => setNewDeliv({ ...newDeliv, note: e.target.value })} />
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={busy || !newDeliv.title.trim()}
                  onClick={() => {
                    void mutate({ deliverables: [...(p.deliverables ?? []), { title: newDeliv.title.trim(), note: newDeliv.note.trim() }] }, "");
                    setNewDeliv({ title: "", note: "" });
                  }}
                >
                  <Plus size={14} aria-hidden /> افزودن
                </button>
              </div>
            )}
          </div>

          {/* milestones */}
          <div>
            <p className="label">مایلستون‌ها</p>
            <ul className="mb-2 space-y-1">
              {(p.milestones ?? []).map((m, i) => {
                const done = m.status === "done";
                return (
                  <li key={i} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-1.5 text-sm dark:bg-slate-800/60">
                    <button
                      type="button"
                      className="flex items-center gap-2 text-right"
                      disabled={!canWrite}
                      onClick={() =>
                        void mutate(
                          { milestones: p.milestones.map((x, j) => (j === i ? { ...x, status: x.status === "done" ? "pending" : "done" } : x)) },
                          ""
                        )
                      }
                    >
                      {done ? (
                        <CheckCircle2 size={16} className="text-emerald-500" aria-hidden />
                      ) : (
                        <Circle size={16} className="text-slate-400" aria-hidden />
                      )}
                      <span className={done ? "text-slate-400 line-through" : ""}>{m.title}</span>
                      {m.due && <span className="num text-[11px] text-slate-400">· {m.due}</span>}
                    </button>
                    {canWrite && (
                      <button type="button" className="text-slate-400 hover:text-rose-500" aria-label="حذف"
                        onClick={() => void mutate({ milestones: p.milestones.filter((_, j) => j !== i) }, "")}>
                        <Trash2 size={14} aria-hidden />
                      </button>
                    )}
                  </li>
                );
              })}
              {(p.milestones ?? []).length === 0 && <li className="text-xs text-slate-400">موردی ثبت نشده.</li>}
            </ul>
            {canWrite && (
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-[10rem] flex-1">
                  <Input placeholder="عنوان مایلستون" value={newMile.title} onChange={(e) => setNewMile({ ...newMile, title: e.target.value })} />
                </div>
                <div className="w-40">
                  <Input type="date" dir="ltr" className="num" value={newMile.due} onChange={(e) => setNewMile({ ...newMile, due: e.target.value })} />
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={busy || !newMile.title.trim()}
                  onClick={() => {
                    void mutate({ milestones: [...(p.milestones ?? []), { title: newMile.title.trim(), due: newMile.due, status: "pending" }] }, "");
                    setNewMile({ title: "", due: "" });
                  }}
                >
                  <Plus size={14} aria-hidden /> افزودن
                </button>
              </div>
            )}
          </div>

          <DispatchSection projectId={p.id} canWrite={canWrite} canDispatch={canDispatchAgent} />

          <p className="text-[11px] text-slate-400">
            ساخته‌شده: {p.created_at ? formatDateTime(p.created_at) : "—"}
            {p.opportunity_id ? ` · فرصت #${faNum(p.opportunity_id)}` : ""}
          </p>
        </div>
      )}

      {/* footer actions */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
        <div className="text-[11px] text-slate-400">
          {p?.status === "delivered"
            ? "این پروژه تحویل شده است."
            : p && ADVANCE_LABEL[p.status]
              ? `مرحله بعد: ${PROJECT_STATUS_LABELS[ADVANCE_NEXT[p.status]] ?? ""}`
              : ""}
        </div>
        <div className="flex items-center gap-2">
          {isAdmin && p && p.status !== "archived" && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setConfirmArchive(true)} disabled={busy}>
              <Archive size={13} aria-hidden className="ml-1" /> بایگانی
            </button>
          )}
          {canWrite && p && ADVANCE_LABEL[p.status] && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void advance()} disabled={busy}>
              {ADVANCE_LABEL[p.status]}
            </button>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmArchive}
        onClose={() => setConfirmArchive(false)}
        onConfirm={() => void doArchive()}
        busy={busy}
        danger
        title="بایگانی پروژه"
        message="این پروژه بایگانی شود؟ از فهرست فعال خارج می‌شود."
        confirmLabel="بایگانی کن"
      />
    </Modal>
  );
}

const ADVANCE_NEXT: Record<string, string> = {
  intake: "briefing",
  briefing: "in_delivery",
  in_delivery: "in_review",
  in_review: "delivered",
};

function DispatchSection({
  projectId,
  canWrite,
  canDispatch,
}: {
  projectId: number;
  canWrite: boolean;
  canDispatch: boolean;
}) {
  const toast = useToast();
  const tasks = useApi(() => api.agentTasks.list(projectId), [projectId]);
  const [busy, setBusy] = useState(false);
  const [openBrief, setOpenBrief] = useState<number | null>(null);

  async function run(fn: () => Promise<unknown>, okMsg: string) {
    setBusy(true);
    try {
      await fn();
      await tasks.reload();
      if (okMsg) toast.success(okMsg);
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در اجرای عملیات");
    } finally {
      setBusy(false);
    }
  }

  const rows = tasks.data ?? [];

  return (
    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100">
          <Bot size={16} aria-hidden className="text-indigo-500" />
          ارجاع به ایجنت کدنویسی
        </p>
        {canWrite && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={busy}
            onClick={() =>
              void run(() => api.agentTasks.createFromProject(projectId), "بریف ساخت ساخته شد (پیش‌نویس)")
            }
          >
            <Plus size={14} aria-hidden /> ساخت بریف ساخت
          </button>
        )}
      </div>
      <p className="mb-3 text-[11px] text-slate-500 dark:text-slate-400">
        دامنه توافقی این پروژه به یک بریف ساخت تبدیل می‌شود؛ پس از تأیید انسانی، آمادهٔ ارجاع به ایجنت
        کدنویسی (MCP) است. تا ایجنتی متصل نشود، ارجاع انجام نمی‌شود.
      </p>

      {tasks.loading ? (
        <LoadingBlock label="در حال بارگذاری تسک‌ها…" />
      ) : rows.length === 0 ? (
        <p className="text-xs text-slate-400">هنوز تسکی ساخته نشده.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((t) => (
            <TaskRow
              key={t.id}
              t={t}
              busy={busy}
              canDispatch={canDispatch}
              briefOpen={openBrief === t.id}
              onToggleBrief={() => setOpenBrief(openBrief === t.id ? null : t.id)}
              onApprove={() => void run(() => api.agentTasks.approve(t.id), "بریف تأیید شد")}
              onDispatch={() => void run(() => api.agentTasks.dispatch(t.id), "به ایجنت ارجاع شد")}
              onCancel={() => void run(() => api.agentTasks.cancel(t.id), "تسک لغو شد")}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function TaskRow({
  t,
  busy,
  canDispatch,
  briefOpen,
  onToggleBrief,
  onApprove,
  onDispatch,
  onCancel,
}: {
  t: AgentTask;
  busy: boolean;
  canDispatch: boolean;
  briefOpen: boolean;
  onToggleBrief: () => void;
  onApprove: () => void;
  onDispatch: () => void;
  onCancel: () => void;
}) {
  const canApprove = canDispatch && t.status === "draft";
  const canDispatchNow = canDispatch && t.status === "ready";
  const canCancel = canDispatch && (t.status === "draft" || t.status === "ready");
  return (
    <li className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="num text-[11px] font-semibold text-slate-400">{t.code}</span>
          <StatusPill
            label={AGENT_TASK_STATUS_LABELS[t.status] ?? t.status}
            tone={AGENT_TASK_STATUS_TONES[t.status] ?? "slate"}
          />
        </div>
        <div className="flex items-center gap-2">
          {canApprove && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onApprove}>
              <Check size={13} aria-hidden className="ml-1" /> تأیید
            </button>
          )}
          {canDispatchNow && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy || !t.adapter_available}
              title={t.adapter_available ? "" : "هنوز ایجنت کدنویسی متصلی ثبت نشده است"}
              onClick={onDispatch}
            >
              <Send size={13} aria-hidden className="ml-1" /> ارجاع
            </button>
          )}
          {canCancel && (
            <button type="button" className="btn btn-secondary btn-sm text-slate-500" disabled={busy} onClick={onCancel} aria-label="لغو تسک">
              <X size={13} aria-hidden />
            </button>
          )}
        </div>
      </div>

      <p className="mt-1 text-sm font-medium text-slate-700 dark:text-slate-200">{t.title}</p>

      {t.status === "ready" && !t.adapter_available && (
        <p className="mt-1 text-[11px] text-amber-600 dark:text-amber-400">
          آمادهٔ ارجاع است، اما هنوز هیچ ایجنت کدنویسی متصل نیست.
        </p>
      )}
      {t.status === "dispatched" && t.result_ref && (
        <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">ارجاع شد به: {t.result_ref}</p>
      )}
      {t.status === "failed" && t.error && (
        <p className="mt-1 text-[11px] text-rose-500">خطا: {t.error}</p>
      )}

      <button type="button" className="mt-2 text-[11px] font-medium text-indigo-600 hover:underline dark:text-indigo-400" onClick={onToggleBrief}>
        {briefOpen ? "بستن بریف" : "نمایش بریف"}
      </button>
      {briefOpen && (
        <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-white p-3 text-[11px] leading-5 text-slate-600 dark:bg-slate-950 dark:text-slate-300">
          {t.brief}
        </pre>
      )}
    </li>
  );
}
