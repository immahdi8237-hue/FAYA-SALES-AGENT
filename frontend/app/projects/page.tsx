"use client";

import { useMemo, useState } from "react";
import {
  Archive,
  Bot,
  Briefcase,
  Check,
  CheckCircle2,
  Circle,
  Download,
  FolderKanban,
  FolderOpen,
  Hammer,
  Play,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  Undo2,
  Upload,
  Wallet,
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
import { api, type AgentArtifact, type AgentOutput, type AgentTask, type Invoice, type ProjectDetail, type ProjectSummary } from "@/lib/api";
import { faNum, formatDateTime, formatIRR } from "@/lib/format";
import {
  AGENT_BUILDER_STATUS_LABELS,
  AGENT_TASK_STATUS_LABELS,
  AGENT_TASK_STATUS_TONES,
  INVOICE_STATUS_LABELS,
  INVOICE_STATUS_TONES,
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

function RevenueStrip({ tick }: { tick: number }) {
  const summary = useApi(() => api.invoices.summary(), [tick]);
  const s = summary.data;
  if (summary.loading || !s) return null;
  if (!s.invoice_count) return null;

  const tiles = [
    { label: "دریافت‌شده", value: formatIRR(s.paid_total), tone: "text-emerald-600 dark:text-emerald-400" },
    { label: "در انتظار پرداخت", value: formatIRR(s.outstanding_total), tone: "text-amber-600 dark:text-amber-400" },
    { label: "نرخ وصول", value: `${faNum(Math.round(s.collection_rate * 100))}٪`, tone: "text-sky-600 dark:text-sky-400" },
    {
      label: "فاکتور معوق",
      value: s.overdue_count ? `${faNum(s.overdue_count)} مورد` : "—",
      tone: s.overdue_count ? "text-red-600 dark:text-red-400" : "text-slate-500",
    },
  ];

  return (
    <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
      {tiles.map((t) => (
        <div key={t.label} className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-[11px] text-slate-500 dark:text-slate-400">{t.label}</p>
          <p className={`mt-1 text-sm font-bold ${t.tone}`}>{t.value}</p>
        </div>
      ))}
    </div>
  );
}

function ProjectsContent() {
  const { loading: authLoading, isAdmin, canReadProjects, canManageProjects, canDispatchAgent } = useAuth();
  const toast = useToast();
  const [statusFilter, setStatusFilter] = useState("");
  const projects = useApi(() => api.projects.list(statusFilter || undefined), [statusFilter]);

  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [moneyTick, setMoneyTick] = useState(0);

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
      <RevenueStrip tick={moneyTick} />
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
          onMoneyChanged={() => setMoneyTick((v) => v + 1)}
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
  onMoneyChanged,
}: {
  id: number;
  canWrite: boolean;
  isAdmin: boolean;
  canDispatchAgent: boolean;
  onClose: () => void;
  onChanged: () => void;
  onMoneyChanged: () => void;
}) {
  const toast = useToast();
  const detail = useApi(() => api.projects.get(id), [id]);
  const [busy, setBusy] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [deliverOpen, setDeliverOpen] = useState(false);
  const [deliveryMsg, setDeliveryMsg] = useState("");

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

  async function doDeliver() {
    if (!p) return;
    setBusy(true);
    try {
      await api.projects.deliver(p.id, { message: deliveryMsg.trim() });
      toast.success("پروژه تحویل مشتری شد");
      setDeliverOpen(false);
      setDeliveryMsg("");
      await detail.reload();
      onChanged();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در تحویل");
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

          <MoneySection
            project={p}
            canWrite={canWrite}
            isAdmin={isAdmin}
            onChanged={() => {
              void detail.reload();
              onChanged();
              onMoneyChanged();
            }}
          />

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
            ? `تحویل شد${p.delivered_at ? ` در ${formatDateTime(p.delivered_at)}` : ""}${
                p.completed_task_count ? ` · ${faNum(p.completed_task_count)} خروجی تأییدشده` : ""
              }`
            : p?.status === "in_review"
              ? p.completed_task_count
                ? "خروجی تأییدشده موجود است — آمادهٔ تحویل به مشتری."
                : "برای تحویل، یک بریف ساخت بسازید و خروجی آن را تأیید کنید."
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
          {canWrite && p && ADVANCE_LABEL[p.status] && p.status !== "in_review" && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void advance()} disabled={busy}>
              {ADVANCE_LABEL[p.status]}
            </button>
          )}
          {canWrite && p && p.status === "in_review" && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setDeliverOpen(true)} disabled={busy}>
              <Send size={13} aria-hidden className="ml-1" /> تحویل به مشتری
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

      <Modal
        open={deliverOpen}
        onClose={() => setDeliverOpen(false)}
        title="تحویل نهایی به مشتری"
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setDeliverOpen(false)}>انصراف</button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void doDeliver()} disabled={busy}>
              {busy ? "در حال ثبت…" : "ثبت تحویل"}
            </button>
          </>
        }
      >
        <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
          با ثبت تحویل، پروژه در مرحلهٔ «تحویل‌شده» قرار می‌گیرد و خروجی‌های تأییدشده به آن متصل می‌شوند.
          ارسال خودکار به مشتری تنها پس از اتصال کانال ارسال فعال می‌شود؛ اینجا سوابق تحویل ثبت می‌گردد.
        </p>
        <Field label="پیام/یادداشت تحویل">
          <Textarea rows={3} value={deliveryMsg} onChange={(e) => setDeliveryMsg(e.target.value)}
            placeholder="مثلاً: نسخه ۱ همراه راهنمای استقرار ارسال شد." />
        </Field>
      </Modal>
    </Modal>
  );
}

const ADVANCE_NEXT: Record<string, string> = {
  intake: "briefing",
  briefing: "in_delivery",
  in_delivery: "in_review",
  in_review: "delivered",
};

function MoneySection({
  project,
  canWrite,
  isAdmin,
  onChanged,
}: {
  project: ProjectDetail;
  canWrite: boolean;
  isAdmin: boolean;
  onChanged: () => void;
}) {
  const toast = useToast();
  const list = useApi(() => api.invoices.list(project.id), [project.id]);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ title: "", amount: "", due: "" });
  const [payFor, setPayFor] = useState<number | null>(null);
  const [pay, setPay] = useState({ amount: "", method: "transfer", reference: "", note: "" });

  const rows = list.data ?? [];
  const invoiced = rows.filter((i) => i.status !== "cancelled").reduce((s, i) => s + i.amount, 0);
  const paid = rows.filter((i) => i.status !== "cancelled").reduce((s, i) => s + i.paid_amount, 0);

  async function run(fn: () => Promise<unknown>, okMsg: string) {
    setBusy(true);
    try {
      await fn();
      await list.reload();
      onChanged();
      if (okMsg) toast.success(okMsg);
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در ثبت مالی");
    } finally {
      setBusy(false);
    }
  }

  function createInvoice() {
    const amount = Number(draft.amount || project.price || 0);
    if (!amount || amount <= 0) {
      toast.error("مبلغ فاکتور را وارد کنید");
      return;
    }
    void run(async () => {
      await api.invoices.create({
        project_id: project.id,
        title: draft.title.trim() || project.title,
        amount,
        due: draft.due,
      });
      setDraft({ title: "", amount: "", due: "" });
      setCreating(false);
    }, "فاکتور ساخته شد");
  }

  return (
    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100">
          <Wallet size={16} aria-hidden className="text-emerald-500" />
          مالی و فاکتورها
        </p>
        {canWrite && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={busy}
            onClick={() => setCreating((v) => !v)}
          >
            <Plus size={14} aria-hidden /> فاکتور جدید
          </button>
        )}
      </div>
      <p className="mb-3 text-[11px] text-slate-500 dark:text-slate-400">
        فاکتور از مبلغ توافقی پروژه ساخته می‌شود؛ اما ثبت پرداخت فقط با تأیید انسانی انجام می‌گیرد، پس
        رقم‌های درآمدی اینجا سابقهٔ واقعی دریافت پول است، نه پیش‌بینی.
      </p>

      <div className="mb-3 grid grid-cols-3 gap-2 text-center">
        {[
          { label: "فاکتور شده", value: invoiced, tone: "text-slate-700 dark:text-slate-200" },
          { label: "دریافت شده", value: paid, tone: "text-emerald-600 dark:text-emerald-400" },
          { label: "در انتظار پرداخت", value: Math.max(invoiced - paid, 0), tone: "text-amber-600 dark:text-amber-400" },
        ].map((c) => (
          <div key={c.label} className="rounded-lg bg-slate-50 p-2 dark:bg-slate-900/60">
            <p className="text-[10px] text-slate-500 dark:text-slate-400">{c.label}</p>
            <p className={`text-[11px] font-bold ${c.tone}`}>{formatIRR(c.value)}</p>
          </div>
        ))}
      </div>

      {creating && (
        <div className="mb-3 space-y-2 rounded-lg border border-dashed border-slate-300 p-3 dark:border-slate-700">
          <div className="grid gap-2 sm:grid-cols-3">
            <Input placeholder="عنوان فاکتور (اختیاری)" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
            <Input
              placeholder={`مبلغ (پیش‌فرض ${formatIRR(project.price ?? 0)})`}
              inputMode="numeric"
              value={draft.amount}
              onChange={(e) => setDraft({ ...draft, amount: e.target.value.replace(/[^\d]/g, "") })}
            />
            <Input type="date" value={draft.due} onChange={(e) => setDraft({ ...draft, due: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={createInvoice}>
              ثبت فاکتور
            </button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setCreating(false)}>
              انصراف
            </button>
          </div>
        </div>
      )}

      {list.loading ? (
        <LoadingBlock label="در حال بارگذاری فاکتورها…" />
      ) : rows.length === 0 ? (
        <p className="text-xs text-slate-400">هنوز فاکتوری ثبت نشده.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((inv) => (
            <InvoiceRow
              key={inv.id}
              inv={inv}
              busy={busy}
              canWrite={canWrite}
              isAdmin={isAdmin}
              payOpen={payFor === inv.id}
              pay={pay}
              setPay={setPay}
              onTogglePay={() => setPayFor(payFor === inv.id ? null : inv.id)}
              onSend={() => {
                void run(() => api.invoices.send(inv.id), "فاکتور صادر شد");
                setPayFor(null);
              }}
              onPay={() => {
                const amount = Number(pay.amount);
                if (!amount || amount <= 0) {
                  toast.error("مبلغ پرداخت را وارد کنید");
                  return;
                }
                void run(async () => {
                  await api.invoices.pay(inv.id, { ...pay, amount });
                  setPay({ amount: "", method: "transfer", reference: "", note: "" });
                }, "پرداخت ثبت شد");
                setPayFor(null);
              }}
              onCancel={() => void run(() => api.invoices.cancel(inv.id), "فاکتور لغو شد")}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function InvoiceRow({
  inv,
  busy,
  canWrite,
  isAdmin,
  payOpen,
  pay,
  setPay,
  onTogglePay,
  onSend,
  onPay,
  onCancel,
}: {
  inv: Invoice;
  busy: boolean;
  canWrite: boolean;
  isAdmin: boolean;
  payOpen: boolean;
  pay: { amount: string; method: string; reference: string; note: string };
  setPay: (v: { amount: string; method: string; reference: string; note: string }) => void;
  onTogglePay: () => void;
  onSend: () => void;
  onPay: () => void;
  onCancel: () => void;
}) {
  return (
    <li className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] text-slate-500">{inv.code}</span>
          <span className="text-xs font-bold text-slate-800 dark:text-slate-100">{inv.title}</span>
          <Badge tone={INVOICE_STATUS_TONES[inv.status] ?? "slate"}>
            {INVOICE_STATUS_LABELS[inv.status] ?? inv.status}
          </Badge>
          {inv.is_overdue && <Badge tone="red">سررسید گذشته</Badge>}
        </div>
        <div className="text-[11px] text-slate-500">
          {formatIRR(inv.amount)}
          {inv.paid_amount > 0 ? ` · دریافت ${formatIRR(inv.paid_amount)}` : ""}
        </div>
      </div>

      {inv.due_at && (
        <p className="mt-1 text-[10px] text-slate-400">سررسید: {formatDateTime(inv.due_at)}</p>
      )}

      {inv.payments && inv.payments.length > 0 && (
        <ul className="mt-2 space-y-1">
          {inv.payments.map((p) => (
            <li key={p.id} className="flex items-center justify-between text-[11px] text-slate-500">
              <span>
                {formatIRR(p.amount)} · {p.method}
                {p.reference ? ` · ${p.reference}` : ""}
              </span>
              <span>{p.paid_at ? formatDateTime(p.paid_at) : ""}</span>
            </li>
          ))}
        </ul>
      )}

      {payOpen && inv.status !== "cancelled" && inv.status !== "paid" && (
        <div className="mt-2 space-y-2 rounded-lg border border-dashed border-slate-300 p-3 dark:border-slate-700">
          <div className="grid gap-2 sm:grid-cols-2">
            <Input
              placeholder={`مبلغ دریافتی (مانده ${formatIRR(inv.outstanding)})`}
              inputMode="numeric"
              value={pay.amount}
              onChange={(e) => setPay({ ...pay, amount: e.target.value.replace(/[^\d]/g, "") })}
            />
            <Select
              value={pay.method}
              onChange={(e) => setPay({ ...pay, method: e.target.value })}
              options={[
                { value: "transfer", label: "حواله/کارت‌به‌کارت" },
                { value: "cash", label: "نقد" },
                { value: "card", label: "کارت" },
                { value: "gateway", label: "درگاه" },
                { value: "manual", label: "سایر" },
              ]}
            />
            <Input placeholder="شمارهٔ مرجع/رسید" value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />
            <Input placeholder="یادداشت (اختیاری)" value={pay.note} onChange={(e) => setPay({ ...pay, note: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={onPay}>
              <Check size={13} aria-hidden /> ثبت پرداخت
            </button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onTogglePay}>
              انصراف
            </button>
          </div>
        </div>
      )}

      {inv.status !== "cancelled" && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {canWrite && inv.status === "draft" && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onSend}>
              <Send size={13} aria-hidden /> صدور فاکتور
            </button>
          )}
          {canWrite && inv.status !== "paid" && !payOpen && (
            <button type="button" className="btn btn-success btn-sm" disabled={busy} onClick={onTogglePay}>
              <Wallet size={13} aria-hidden /> ثبت پرداخت
            </button>
          )}
          {isAdmin && inv.paid_amount === 0 && (
            <button type="button" className="btn btn-secondary btn-sm text-slate-500" disabled={busy} onClick={onCancel}>
              <X size={13} aria-hidden /> لغو
            </button>
          )}
        </div>
      )}
    </li>
  );
}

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
          ساخت و تحویل کار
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
        دامنهٔ توافقی این پروژه به یک بریف ساخت تبدیل می‌شود. به‌صورت پیش‌فرض «فایا ایجنت» (سازنده محلی) بریف را
        می‌خواند، برنامه ساخت را می‌چیند و خروجی را خودش تولید و بررسی می‌کند؛ هر مقداری که کارفرما نگفته باشد به‌صورت
        پرسش باز و جای‌نشان علامت‌گذاری می‌شود و هیچ ادعایی ساخته نمی‌شود. پس از ارجاع، دکمهٔ «ساخت با فایا ایجنت»
        خروجی را می‌سازد و برای بازبینی انسانی می‌گذارد. استفاده از ایجنت کدنویسی خارجی فقط یک افزونه اختیاری است که از
        بخش مدیریت فعال می‌شود.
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
              canWrite={canWrite}
              canDispatch={canDispatch}
              briefOpen={openBrief === t.id}
              onToggleBrief={() => setOpenBrief(openBrief === t.id ? null : t.id)}
              onApprove={() => void run(() => api.agentTasks.approve(t.id), "بریف تأیید شد")}
              onDispatch={() => void run(() => api.agentTasks.dispatch(t.id), "به ایجنت ارجاع شد")}
              onCancel={() => void run(() => api.agentTasks.cancel(t.id), "تسک لغو شد")}
              onStart={() => void run(() => api.agentTasks.start(t.id), "ساخت شروع شد")}
              onSubmit={(outputs, summary) =>
                void run(
                  () => api.agentTasks.submit(t.id, { outputs, result_summary: summary }),
                  "خروجی برای بازبینی ثبت شد"
                )
              }
              onAccept={() => void run(() => api.agentTasks.accept(t.id), "خروجی تأیید نهایی شد")}
              onRework={(reason) => void run(() => api.agentTasks.rework(t.id, reason), "برای اصلاح برگشت داده شد")}
              onBuild={() =>
                void run(() => api.agentTasks.build(t.id), "سازنده محلی خروجی را ساخت؛ در انتظار بازبینی انسانی است")
              }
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
  canWrite,
  canDispatch,
  briefOpen,
  onToggleBrief,
  onApprove,
  onDispatch,
  onCancel,
  onStart,
  onSubmit,
  onAccept,
  onRework,
  onBuild,
}: {
  t: AgentTask;
  busy: boolean;
  canWrite: boolean;
  canDispatch: boolean;
  briefOpen: boolean;
  onToggleBrief: () => void;
  onApprove: () => void;
  onDispatch: () => void;
  onCancel: () => void;
  onStart: () => void;
  onSubmit: (outputs: AgentOutput[], summary: string) => void;
  onAccept: () => void;
  onRework: (reason: string) => void;
  onBuild: () => void;
}) {
  const toast = useToast();
  const [staged, setStaged] = useState<AgentOutput[]>([]);
  const [draftOut, setDraftOut] = useState({ title: "", url: "", note: "" });
  const [summary, setSummary] = useState("");
  const [reworkOpen, setReworkOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [files, setFiles] = useState<AgentArtifact[] | null>(null);
  const [loadingFiles, setLoadingFiles] = useState(false);

  const isLocalBuilder = t.agent_kind === "faya_local_agent";
  const builderCounts = t.builder?.validation?.counts;
  const pendingParams = t.builder?.pending_parameters ?? [];
  const canBuild =
    canDispatch && isLocalBuilder && ["ready", "dispatched", "in_progress", "review"].includes(t.status);
  const canApprove = canDispatch && t.status === "draft";
  const canDispatchNow = canDispatch && t.status === "ready";
  const canCancel = canDispatch && (t.status === "draft" || t.status === "ready");
  const canStart = canWrite && (t.status === "ready" || t.status === "dispatched");
  const canSubmit = canWrite && (t.status === "in_progress" || t.status === "dispatched");
  const canAccept = canDispatch && t.status === "review";

  async function loadFiles() {
    if (files) return setFiles(null);
    setLoadingFiles(true);
    try {
      const out = await api.agentTasks.artifacts(t.id);
      setFiles(out.files);
    } catch {
      toast.error("فایل‌های خروجی خوانده نشد");
    } finally {
      setLoadingFiles(false);
    }
  }

  async function saveFile(path: string) {
    try {
      const blob = await api.agentTasks.downloadFile(t.id, path);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = path.split("/").pop() || "file";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch {
      toast.error("دریافت فایل ناموفق بود");
    }
  }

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
        <div className="flex flex-wrap items-center gap-2">
          {canApprove && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={onApprove}>
              <Check size={13} aria-hidden className="ml-1" /> تأیید بریف
            </button>
          )}
          {canDispatchNow && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={busy || !t.adapter_available}
              title={t.adapter_available ? "" : "هنوز ایجنت کدنویسی متصلی ثبت نشده است"}
              onClick={onDispatch}
            >
              <Send size={13} aria-hidden className="ml-1" /> ارجاع به ایجنت
            </button>
          )}
          {canStart && (
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={onStart}>
              <Play size={13} aria-hidden className="ml-1" /> شروع ساخت
            </button>
          )}
          {canBuild && (
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={onBuild}>
              <Hammer size={13} aria-hidden className="ml-1" /> ساخت با فایا ایجنت
            </button>
          )}
          {isLocalBuilder && (t.builder?.artifact_count ?? 0) > 0 && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy || loadingFiles} onClick={() => void loadFiles()}>
              <FolderOpen size={13} aria-hidden className="ml-1" />
              {files ? "بستن فایل‌ها" : `فایل‌های خروجی (${faNum(t.builder?.artifact_count ?? 0)})`}
            </button>
          )}
          {canAccept && (
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={onAccept}>
              <Check size={13} aria-hidden className="ml-1" /> تأیید خروجی
            </button>
          )}
          {canAccept && (
            <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setReworkOpen(true)}>
              <Undo2 size={13} aria-hidden className="ml-1" /> برگشت برای اصلاح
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
          آمادهٔ ساخت است؛ ارجاع خودکار هنوز ممکن نیست اما تیم می‌تواند ساخت را شروع کند.
        </p>
      )}
      {t.status === "review" && (
        <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
          خروجی ثبت شده و در انتظار بازبینی انسانی است — تا تأیید نشود، به مشتری تحویل نمی‌شود.
        </p>
      )}
      {t.status === "completed" && (
        <p className="mt-1 text-[11px] text-emerald-600 dark:text-emerald-400">
          خروجی تأیید شد{t.result_summary ? `: ${t.result_summary}` : ""}
        </p>
      )}
      {t.status === "dispatched" && t.result_ref && (
        <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">ارجاع شد به: {t.result_ref}</p>
      )}
      {t.status === "failed" && t.error && (
        <p className="mt-1 text-[11px] text-rose-500">خطا: {t.error}</p>
      )}

      {(t.outputs?.length ?? 0) > 0 && (
        <div className="mt-2">
          <p className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">خروجی‌های ثبت‌شده</p>
          <ul className="mt-1 space-y-1">
            {t.outputs.map((o, i) => {
              // Builder output URLs are server-relative and need the bearer token, so a plain anchor
              // would land on the frontend origin and 404. Route them through the authenticated download.
              const artifactPath = o.url?.includes("/artifacts/download?path=")
                ? new URL(o.url, window.location.origin).searchParams.get("path")
                : null;
              return (
                <li key={i} className="text-xs text-slate-600 dark:text-slate-300">
                  {artifactPath ? (
                    <button
                      type="button"
                      className="text-indigo-600 hover:underline dark:text-indigo-400"
                      onClick={() => void saveFile(artifactPath)}
                    >
                      {o.title}
                    </button>
                  ) : o.url ? (
                    <a href={o.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline dark:text-indigo-400">
                      {o.title}
                    </a>
                  ) : (
                    <span className="font-medium">{o.title}</span>
                  )}
                  {o.note && <span className="mr-2 text-slate-400">— {o.note}</span>}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {isLocalBuilder && (
        <div className="mt-2 rounded-lg border border-slate-200 bg-white/70 p-2.5 dark:border-slate-700 dark:bg-slate-900/40">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="font-semibold text-slate-500 dark:text-slate-400">فایا ایجنت (سازنده محلی)</span>
            {t.builder?.branch_label && <Badge tone="indigo">{t.builder.branch_label}</Badge>}
            {builderCounts && (
              <span className="num text-slate-500 dark:text-slate-400">
                {faNum(builderCounts.total)} فایل — {faNum(builderCounts.ok)} سالم، {faNum(builderCounts.needs_input)} منتظر مقدار،{" "}
                {faNum(builderCounts.issue)} اشکال
              </span>
            )}
            {builderCounts && builderCounts.issue > 0 && <Badge tone="red">باید اصلاح شود</Badge>}
            {builderCounts && builderCounts.issue === 0 && builderCounts.total > 0 && (
              <Badge tone="green">بدون اشکال فنی</Badge>
            )}
          </div>

          {pendingParams.length > 0 && (
            <div className="mt-2">
              <p className="text-[11px] font-semibold text-amber-600 dark:text-amber-400">
                پرسش‌های باز از کارفرما ({faNum(pendingParams.length)}) — تا این مقدارها گرفته نشود، خروجی تحویل نهایی نیست
              </p>
              <ul className="mt-1 space-y-1 text-[11px] text-slate-600 dark:text-slate-300">
                {pendingParams.map((p) => (
                  <li key={p.key}>— {p.question_fa}</li>
                ))}
              </ul>
            </div>
          )}

          {loadingFiles && <p className="mt-2 text-[11px] text-slate-400">در حال خواندن فایل‌ها…</p>}
          {files && !loadingFiles && (
            <ul className="mt-2 grid gap-1 sm:grid-cols-2">
              {files.map((f) => (
                <li key={f.path} className="flex items-center justify-between gap-2 text-[11px]">
                  <span dir="ltr" className="truncate text-slate-600 dark:text-slate-300" title={f.path}>
                    {f.path}
                  </span>
                  <span className="flex shrink-0 items-center gap-1">
                    <Badge tone={f.status === "issue" ? "red" : f.status === "needs_input" ? "amber" : "green"}>
                      {AGENT_BUILDER_STATUS_LABELS[f.status] ?? f.status}
                    </Badge>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm px-1.5 py-0.5"
                      onClick={() => void saveFile(f.path)}
                      aria-label={`دریافت ${f.path}`}
                    >
                      <Download size={12} aria-hidden />
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {canSubmit && (
        <div className="mt-3 rounded-lg border border-dashed border-slate-300 p-3 dark:border-slate-700">
          <p className="mb-2 text-[11px] font-semibold text-slate-500 dark:text-slate-400">ثبت خروجی برای بازبینی</p>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[9rem] flex-[2]">
              <Input placeholder="عنوان خروجی (ریپو، لینک تحویل…)" value={draftOut.title}
                onChange={(e) => setDraftOut({ ...draftOut, title: e.target.value })} />
            </div>
            <div className="min-w-[9rem] flex-[2]">
              <Input placeholder="لینک (اختیاری)" dir="ltr" value={draftOut.url}
                onChange={(e) => setDraftOut({ ...draftOut, url: e.target.value })} />
            </div>
            <div className="min-w-[8rem] flex-1">
              <Input placeholder="توضیح" value={draftOut.note}
                onChange={(e) => setDraftOut({ ...draftOut, note: e.target.value })} />
            </div>
            <button type="button" className="btn btn-secondary btn-sm" disabled={!draftOut.title.trim()}
              onClick={() => {
                setStaged([...staged, { title: draftOut.title.trim(), url: draftOut.url.trim(), note: draftOut.note.trim() }]);
                setDraftOut({ title: "", url: "", note: "" });
              }}>
              <Plus size={14} aria-hidden /> افزودن
            </button>
          </div>
          {staged.length > 0 && (
            <ul className="mt-2 space-y-1">
              {staged.map((o, i) => (
                <li key={i} className="flex items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-300">
                  <span>{o.title}{o.url ? ` · ${o.url}` : ""}</span>
                  <button type="button" className="text-slate-400 hover:text-rose-500" aria-label="حذف"
                    onClick={() => setStaged(staged.filter((_, j) => j !== i))}>
                    <Trash2 size={13} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-2 flex flex-wrap items-end gap-2">
            <div className="min-w-[12rem] flex-1">
              <Input placeholder="خلاصهٔ نتیجه برای بازبین" value={summary} onChange={(e) => setSummary(e.target.value)} />
            </div>
            <button type="button" className="btn btn-primary btn-sm" disabled={busy || staged.length === 0}
              onClick={() => { onSubmit(staged, summary.trim()); setStaged([]); setSummary(""); }}>
              <Upload size={13} aria-hidden className="ml-1" /> ارسال به بازبینی
            </button>
          </div>
        </div>
      )}

      {reworkOpen && canAccept && (
        <div className="mt-2 flex flex-wrap items-end gap-2 rounded-lg border border-dashed border-slate-300 p-3 dark:border-slate-700">
          <div className="min-w-[12rem] flex-1">
            <Input placeholder="دلیل برگشت برای اصلاح" value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !reason.trim()}
            onClick={() => { onRework(reason.trim()); setReason(""); setReworkOpen(false); }}>
            ثبت برگشت
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setReworkOpen(false)}>انصراف</button>
        </div>
      )}

      {(t.progress_log?.length ?? 0) > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-[11px] font-medium text-slate-500 dark:text-slate-400">
            گزارش پیشرفت ({faNum(t.progress_log.length)} مورد)
          </summary>
          <ul className="mt-1 space-y-1 pr-2">
            {t.progress_log.map((e, i) => (
              <li key={i} className="text-[11px] text-slate-500 dark:text-slate-400">
                <span className="num">{e.at ? formatDateTime(e.at) : ""}</span> · {e.by}: {e.note}
              </li>
            ))}
          </ul>
        </details>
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
