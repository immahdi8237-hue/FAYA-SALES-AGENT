"use client";

import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CalendarClock,
  CalendarDays,
  CalendarPlus,
  Check,
  Clock,
  Copy,
  Image as ImageIcon,
  Lightbulb,
  Mail,
  Megaphone,
  Package,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Shuffle,
  Trash2,
  Upload,
  Wand2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { Modal } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { Field, Input, Toggle } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import {
  api,
  ApiError,
  type AnglePerf,
  type CalendarSlotRow,
  type CalendarView,
  type CampaignLinks,
  type CampaignReport,
  type ChannelRoiRow,
  type ContentIdeaRow,
  type ContentPieceOut,
  type DigestPreview,
  type HealthBlocker,
  type HealthSummary,
  type IdeaList,
  type PerformanceInsights,
  type PublishPack,
  type ScoreRow,
  type MarketingCampaignIn,
  type MarketingCampaignOut,
  type MarketingChannelOut,
  type MetricImportResult,
  type NurtureSequenceOut,
  type ReportsSummary,
  type SchedulerPreview,
  type SchedulerStatus,
  type TimingInsights,
} from "@/lib/api";
import { faNum } from "@/lib/format";

const TABS = [
  { key: "overview", label: "نمای کلی" },
  { key: "campaigns", label: "کمپین‌ها" },
  { key: "content", label: "استودیو محتوا" },
  { key: "calendar", label: "تقویم محتوایی" },
  { key: "ideas", label: "ایده‌های محتوا" },
  { key: "reports", label: "گزارش عملکرد" },
  { key: "channels", label: "کانال‌ها" },
  { key: "nurture", label: "پرورش سرنخ" },
] as const;

const IDEA_SOURCE_LABEL: Record<string, string> = {
  manual: "دستی",
  opportunity: "فرصت",
  keyword: "کلیدواژه",
};
const IDEA_STATUS_LABEL: Record<string, string> = {
  new: "جدید",
  queued: "در صف",
  used: "تبدیل‌شده",
  dismissed: "ردشده",
};
const IDEA_STATUS_TONE: Record<string, "slate" | "amber" | "sky" | "green" | "red" | "violet"> = {
  new: "sky",
  queued: "amber",
  used: "green",
  dismissed: "red",
};

const CONTENT_STATUS_LABEL: Record<string, string> = {
  draft: "پیش‌نویس",
  awaiting_approval: "در انتظار تأیید",
  approved: "تأییدشده",
  rejected: "ردشده",
  scheduled: "زمان‌بندی‌شده",
  published: "منتشرشده",
  failed: "ناموفق",
};
const CONTENT_STATUS_TONE: Record<string, "slate" | "amber" | "sky" | "green" | "red" | "violet"> = {
  draft: "slate",
  awaiting_approval: "amber",
  approved: "sky",
  rejected: "red",
  scheduled: "violet",
  published: "green",
  failed: "red",
};
const CAMPAIGN_STATUS_LABEL: Record<string, string> = {
  draft: "پیش‌نویس",
  active: "فعال",
  paused: "متوقف",
  completed: "تکمیل‌شده",
  archived: "بایگانی",
};
const CHANNEL_LABEL: Record<string, string> = {
  telegram_channel: "کانال تلگرام",
  email_list: "خبرنامه ایمیلی",
  website_blog: "وبلاگ سایت",
  linkedin_page: "صفحه لینکدین",
  instagram: "اینستاگرام",
  test: "کانال تست",
};
const SLOT_STATUS_LABEL: Record<string, string> = {
  empty: "خالی",
  filled: "پیش‌نویس آماده",
  scheduled: "زمان‌بندی‌شده",
  published: "منتشرشده",
  cancelled: "لغوشده",
};
const SLOT_STATUS_TONE: Record<string, "slate" | "amber" | "sky" | "green" | "red" | "violet"> = {
  empty: "slate",
  filled: "amber",
  scheduled: "violet",
  published: "green",
  cancelled: "red",
};

export default function MarketingPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("overview");
  return (
    <AppShell title="بازاریابی">
      <div className="mb-4 flex flex-wrap gap-1.5">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              tab === t.key
                ? "bg-primary-600 text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "overview" && <OverviewTab />}
      {tab === "campaigns" && <CampaignsTab />}
      {tab === "content" && <ContentTab />}
      {tab === "calendar" && <CalendarTab />}
      {tab === "ideas" && <IdeasTab />}
      {tab === "reports" && <ReportsTab />}
      {tab === "channels" && <ChannelsTab />}
      {tab === "nurture" && <NurtureTab />}
    </AppShell>
  );
}

// ------------------------------------------------------------------ overview
function OverviewTab() {
  const a = useApi(() => api.marketing.analytics(), []);
  const run = useApi(() => api.marketing.analyticsCampaigns(), []);
  const { toast } = useToast();
  const { isSalesManager } = useAuth();
  const [busy, setBusy] = useState(false);

  async function triggerRun() {
    setBusy(true);
    try {
      const r = await api.marketing.run();
      toast(r.message, "success");
      setTimeout(() => {
        a.reload();
        run.reload();
      }, 4000);
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "اجرا ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  if (a.loading) return <CardSkeleton count={4} />;
  if (a.error) return <ErrorState message={a.error} onRetry={a.reload} />;
  const ov = a.data!;
  const f = ov.funnel;

  return (
    <div className="space-y-5">
      <SectionCard
        title="عملکرد خط بازاریابی"
        description="اعداد فقط از رویدادهای واقعی ثبت‌شده محاسبه می‌شوند؛ هیچ بازدیدی از خود ساخته نمی‌شود."
        actions={
          isSalesManager ? (
            <button type="button" className="btn-primary btn-sm" onClick={triggerRun} disabled={busy}>
              <Play size={14} aria-hidden />
              {busy ? "در حال اجرا…" : "اجرای چرخه بازاریابی"}
            </button>
          ) : undefined
        }
      >
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="کمپین فعال" value={ov.campaigns_active} />
          <Stat label="در انتظار تأیید" value={f.awaiting_approval} />
          <Stat label="تأییدشده" value={f.approved} />
          <Stat label="منتشرشده" value={f.published} />
          <Stat label="لیدها" value={ov.engagement.leads} />
          <Stat label="MQL" value={ov.engagement.mqls} />
          <Stat label="بازدید (ثبت‌شده)" value={ov.engagement.impressions} />
          <Stat label="نرخ کلیک %" value={ov.engagement.ctr_pct} decimals />
        </div>
      </SectionCard>

      {ov.channels.length > 0 && (
        <SectionCard title="توزیع محتوا به تفکیک کانال">
          <ul className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
            {ov.channels.map((c) => (
              <li key={c.channel} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
                <span className="font-medium text-slate-700 dark:text-slate-200">
                  {CHANNEL_LABEL[c.channel] ?? c.channel}
                </span>
                <span className="num text-slate-500">
                  {faNum(c.published)} / {faNum(c.pieces)} منتشرشده
                </span>
              </li>
            ))}
          </ul>
        </SectionCard>
      )}

      <SectionCard title="کمپین‌ها">
        {run.loading ? (
          <CardSkeleton count={2} />
        ) : !(run.data ?? []).length ? (
          <EmptyState title="کمپینی ثبت نشده" description="از تب «کمپین‌ها» یک کمپین بسازید." icon={<Megaphone size={38} strokeWidth={1.25} aria-hidden />} />
        ) : (
          <ul className="space-y-2">
            {run.data!.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
                <span className="font-bold text-slate-800 dark:text-slate-100">{c.name}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill label={CAMPAIGN_STATUS_LABEL[c.status] ?? c.status} tone={c.status === "active" ? "green" : "slate"} />
                  <span className="num text-emerald-600">منتشر {faNum(c.published)}</span>
                  <span className="num text-amber-600">تأیید {faNum(c.awaiting_approval)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  );
}

function Stat({ label, value, decimals }: { label: string; value: number; decimals?: boolean }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
      <div className="text-[11px] text-slate-500 dark:text-slate-400">{label}</div>
      <div className="num mt-1 text-xl font-extrabold text-slate-800 dark:text-slate-100">
        {decimals ? value.toFixed(1) : faNum(Math.round(value))}
      </div>
    </div>
  );
}

// ----------------------------------------------------------------- campaigns
function CampaignsTab() {
  const { toast } = useToast();
  const { isSalesManager } = useAuth();
  const campaigns = useApi(() => api.marketing.listCampaigns(), []);
  const channels = useApi(() => api.marketing.listChannels(), []);
  const [editing, setEditing] = useState<MarketingCampaignOut | "new" | null>(null);
  const [busy, setBusy] = useState(false);

  async function generate(c: MarketingCampaignOut) {
    setBusy(true);
    try {
      const pieces = await api.marketing.generate(c.id, { count: 1 });
      toast(`${pieces.length} محتوا تولید شد و در درگاه تأیید قرار گرفت`, "success");
      campaigns.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "تولید محتوا ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  if (campaigns.loading) return <CardSkeleton count={3} />;
  if (campaigns.error) return <ErrorState message={campaigns.error} onRetry={campaigns.reload} />;
  const items = campaigns.data ?? [];

  return (
    <div className="space-y-5">
      <SectionCard
        title="کمپین‌های بازاریابی"
        description="محتوا بر اساس پروفایل تأییدشده شرکت و فقط با موتور محلی/هوش مصنوعی سالم تولید می‌شود."
        actions={isSalesManager ? (
          <button type="button" className="btn-primary btn-sm" onClick={() => setEditing("new")}>
            <Plus size={14} aria-hidden /> کمپین جدید
          </button>
        ) : undefined}
      >
        {!items.length ? (
          <EmptyState title="کمپینی وجود ندارد" description="یک کمپین با هدف، کانال‌ها و خدمات هدف بسازید." icon={<Megaphone size={38} strokeWidth={1.25} aria-hidden />} />
        ) : (
          <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {items.map((c) => (
              <li key={c.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">{c.name}</h3>
                    <p className="mt-1 text-[11px] text-slate-500 line-clamp-2">{c.theme || "بدون موضوع محوری"}</p>
                  </div>
                  <StatusPill label={CAMPAIGN_STATUS_LABEL[c.status] ?? c.status} tone={c.status === "active" ? "green" : "slate"} />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
                  {(c.channels ?? []).map((k) => (
                    <Badge key={k} tone="violet">{CHANNEL_LABEL[k] ?? k}</Badge>
                  ))}
                  {(c.services ?? []).slice(0, 3).map((s) => (
                    <Badge key={s} tone="indigo">{s}</Badge>
                  ))}
                  <span className="num text-slate-400">
                    تولیدشده {faNum(c.pieces_produced)}/{faNum(c.goal_pieces)}
                  </span>
                  {c.auto_publish && <Badge tone="amber">انتشار خودکار (کانال‌های تأییدشده)</Badge>}
                </div>
                {isSalesManager && (
                  <div className="mt-3 flex justify-end gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                    <button type="button" className="btn-secondary btn-sm" onClick={() => generate(c)} disabled={busy}>
                      <Plus size={13} aria-hidden /> تولید محتوا
                    </button>
                    <button type="button" className="btn-secondary btn-sm" onClick={() => setEditing(c)}>
                      <Pencil size={13} aria-hidden /> ویرایش
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {editing !== null && (
        <CampaignModal
          campaign={editing === "new" ? null : editing}
          channelKeys={(channels.data ?? []).map((c) => c.key)}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); campaigns.reload(); }}
        />
      )}
    </div>
  );
}

function CampaignModal({
  campaign, channelKeys, onClose, onSaved,
}: {
  campaign: MarketingCampaignOut | null;
  channelKeys: string[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { toast } = useToast();
  const [form, setForm] = useState<MarketingCampaignIn>(
    campaign
      ? {
          name: campaign.name, objective: campaign.objective, status: campaign.status, theme: campaign.theme,
          services: campaign.services, channels: campaign.channels, cadence_days: campaign.cadence_days,
          goal_pieces: campaign.goal_pieces, goal_leads: campaign.goal_leads, auto_publish: campaign.auto_publish,
        }
      : { name: "", objective: "lead_gen", status: "active", theme: "", services: [], channels: ["test"], goal_pieces: 8 }
  );
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!form.name.trim()) { toast("نام کمپین الزامی است", "error"); return; }
    setBusy(true);
    try {
      if (campaign) { await api.marketing.updateCampaign(campaign.id, form); toast("کمپین به‌روزرسانی شد", "success"); }
      else { await api.marketing.createCampaign(form); toast("کمپین جدید ایجاد شد", "success"); }
      onSaved();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ذخیره ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  return (
    <Modal open onClose={onClose} wide title={campaign ? `ویرایش کمپین — ${campaign.name}` : "کمپین جدید"}
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>انصراف</button>
        <button type="button" className="btn-primary" onClick={save} disabled={busy}>{busy ? "در حال ذخیره…" : "ذخیره"}</button>
      </>}>
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label="نام کمپین" required>
            <Input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
          </Field>
          <Field label="موضوع محوری">
            <Input value={form.theme ?? ""} onChange={(e) => setForm((f) => ({ ...f, theme: e.target.value }))} />
          </Field>
          <Field label="هدف">
            <select className="input" value={form.objective} onChange={(e) => setForm((f) => ({ ...f, objective: e.target.value }))}>
              <option value="lead_gen">تولید سرنخ</option>
              <option value="brand_awareness">آگاهی از برند</option>
              <option value="product_launch">معرفی محصول</option>
              <option value="content">محتوا</option>
              <option value="nurture">پرورش</option>
            </select>
          </Field>
          <Field label="وضعیت">
            <select className="input" value={form.status} onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}>
              <option value="draft">پیش‌نویس</option>
              <option value="active">فعال</option>
              <option value="paused">متوقف</option>
              <option value="completed">تکمیل‌شده</option>
            </select>
          </Field>
          <Field label={`هدف محتوا: ${faNum(form.goal_pieces ?? 8)}`}>
            <input type="range" min={1} max={30} value={form.goal_pieces ?? 8}
              onChange={(e) => setForm((f) => ({ ...f, goal_pieces: Number(e.target.value) }))}
              className="w-full accent-primary-600" aria-label="هدف محتوا" />
          </Field>
          <Field label={`فاصله تولید (روز): ${faNum(form.cadence_days ?? 7)}`}>
            <input type="range" min={1} max={30} value={form.cadence_days ?? 7}
              onChange={(e) => setForm((f) => ({ ...f, cadence_days: Number(e.target.value) }))}
              className="w-full accent-primary-600" aria-label="فاصله تولید" />
          </Field>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label="خدمات هدف (با Enter)">
            <ChipsInput items={form.services ?? []} onChange={(v) => setForm((f) => ({ ...f, services: v }))} />
          </Field>
          <div>
            <p className="label">کانال‌ها</p>
            <div className="flex flex-wrap gap-2">
              {channelKeys.map((k) => {
                const sel = (form.channels ?? []).includes(k);
                return (
                  <button key={k} type="button" aria-pressed={sel}
                    onClick={() => setForm((f) => ({ ...f, channels: sel ? (f.channels ?? []).filter((x) => x !== k) : [...(f.channels ?? []), k] }))}
                    className={`rounded-full border px-3 py-1 text-[11px] font-medium ${sel ? "border-primary-600 bg-primary-600 text-white" : "border-slate-300 text-slate-600 dark:border-slate-700 dark:text-slate-300"}`}>
                    {CHANNEL_LABEL[k] ?? k}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
        <Toggle checked={form.auto_publish ?? false} onChange={(v) => setForm((f) => ({ ...f, auto_publish: v }))}
          label="انتشار خودکار (فقط کانال‌های تأییدشده؛ محتوا همچنان در درگاه انسانی می‌ماند)" />
      </div>
    </Modal>
  );
}

// -------------------------------------------------------------------- content
function ContentTab() {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const [status, setStatus] = useState("awaiting_approval");
  const content = useApi(() => api.marketing.listContent({ status, page_size: 50 }), [status]);
  const campaigns = useApi(() => api.marketing.listCampaigns(), []);
  const [detail, setDetail] = useState<ContentPieceOut | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const canApprove = isAdmin || isSalesManager;

  async function act(p: ContentPieceOut, fn: () => Promise<unknown>, msg: string) {
    setBusy(p.id);
    try { await fn(); toast(msg, "success"); content.reload(); if (detail?.id === p.id) setDetail(null); }
    catch (err) { toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error"); }
    finally { setBusy(null); }
  }

  return (
    <div className="space-y-5">
      <SectionCard
        title="استودیو محتوا"
        description="هیچ محتوایی بدون تأیید انسانی منتشر نمی‌شود. انتشار خودکار فقط برای کانال‌های تأییدشده."
        actions={
          <select className="input h-9 w-auto text-xs" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="awaiting_approval">در انتظار تأیید</option>
            <option value="approved">تأییدشده</option>
            <option value="scheduled">زمان‌بندی‌شده</option>
            <option value="published">منتشرشده</option>
            <option value="draft">پیش‌نویس</option>
            <option value="">همه</option>
          </select>
        }
      >
        {content.loading ? <CardSkeleton count={3} /> : content.error ? (
          <ErrorState message={content.error} onRetry={content.reload} />
        ) : !(content.data ?? []).length ? (
          <EmptyState title="محتوایی در این وضعیت نیست" icon={<Megaphone size={38} strokeWidth={1.25} aria-hidden />} />
        ) : (
          <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {content.data!.map((p) => (
              <li key={p.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex items-start justify-between gap-2">
                  <button type="button" onClick={() => setDetail(p)} className="text-right">
                    <h3 className="text-sm font-bold text-slate-800 hover:text-primary-600 dark:text-slate-100">{p.title || "(بدون تیتر)"}</h3>
                  </button>
                  <StatusPill label={CONTENT_STATUS_LABEL[p.status] ?? p.status} tone={CONTENT_STATUS_TONE[p.status] ?? "slate"} />
                </div>
                <p className="mt-2 text-[11px] text-slate-500 line-clamp-3 whitespace-pre-wrap">{p.body}</p>
                <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                  <Badge tone="violet">{CHANNEL_LABEL[p.channel_key] ?? p.channel_key}</Badge>
                  <Badge tone="slate">{p.engine}</Badge>
                  {p.hashtags?.slice(0, 4).map((h) => <Badge key={h} tone="sky">{h}</Badge>)}
                </div>
                <div className="mt-3 flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                  {canApprove && p.status === "awaiting_approval" && (
                    <button type="button" className="btn-primary btn-sm" onClick={() => act(p, () => api.marketing.approveContent(p.id), "محتوا تأیید شد")} disabled={busy === p.id}>
                      <Check size={13} aria-hidden /> تأیید
                    </button>
                  )}
                  {canApprove && p.status === "awaiting_approval" && (
                    <button type="button" className="btn-secondary btn-sm text-rose-600 dark:text-rose-400" onClick={() => act(p, () => api.marketing.rejectContent(p.id, "رد دستی"), "محتوا رد شد")} disabled={busy === p.id}>
                      <X size={13} aria-hidden /> رد
                    </button>
                  )}
                  {isSalesManager && p.status === "approved" && (
                    <button type="button" className="btn-secondary btn-sm" onClick={() => act(p, () => api.marketing.publishContent(p.id), "انتشار انجام شد")} disabled={busy === p.id}>
                      <Send size={13} aria-hidden /> انتشار
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {detail && (
        <ContentDetailModal
          piece={detail}
          campaigns={campaigns.data ?? []}
          canApprove={canApprove}
          canWrite={isSalesManager || isAdmin}
          onClose={() => setDetail(null)}
          onChanged={() => { content.reload(); setDetail(null); }}
        />
      )}
    </div>
  );
}

function ContentDetailModal({
  piece, campaigns, canApprove, canWrite, onClose, onChanged,
}: {
  piece: ContentPieceOut;
  campaigns: MarketingCampaignOut[];
  canApprove: boolean;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { toast } = useToast();
  const [body, setBody] = useState(piece.body);
  const [sched, setSched] = useState("");
  const [busy, setBusy] = useState(false);
  const [targets, setTargets] = useState<string[]>([]);

  async function run(fn: () => Promise<unknown>, msg: string) {
    setBusy(true);
    try { await fn(); toast(msg, "success"); onChanged(); }
    catch (err) { toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error"); }
    finally { setBusy(false); }
  }

  return (
    <Modal open onClose={onClose} wide title={piece.title || "جزئیات محتوا"}
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose}>بستن</button>
        {canApprove && piece.status === "awaiting_approval" && (
          <button type="button" className="btn-primary" disabled={busy}
            onClick={() => run(() => api.marketing.approveContent(piece.id, { edited_content: body }), "تأیید و ذخیره شد")}>
            تأیید با ویرایش
          </button>
        )}
      </>}>
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2 text-[11px]">
          <StatusPill label={CONTENT_STATUS_LABEL[piece.status] ?? piece.status} tone={CONTENT_STATUS_TONE[piece.status] ?? "slate"} />
          <Badge tone="violet">{CHANNEL_LABEL[piece.channel_key] ?? piece.channel_key}</Badge>
          <Badge tone="slate">موتور: {piece.engine}</Badge>
          {piece.campaign_id && <Badge tone="indigo">کمپین #{faNum(piece.campaign_id)}: {campaigns.find((c) => c.id === piece.campaign_id)?.name ?? ""}</Badge>}
        </div>
        <Field label="متن محتوا">
          <textarea className="input min-h-[12rem] font-body" value={body} onChange={(e) => setBody(e.target.value)} dir="rtl" />
        </Field>
        {!!piece.hashtags?.length && <div className="flex flex-wrap gap-1.5">{piece.hashtags.map((h) => <Badge key={h} tone="sky">{h}</Badge>)}</div>}
        {piece.validation && !!Object.keys(piece.validation).length && (
          <pre className="overflow-auto rounded-lg bg-slate-50 p-2 text-[10px] text-slate-500 dark:bg-slate-900">{JSON.stringify(piece.validation, null, 2)}</pre>
        )}
        <PublishPackPanel piece={piece} />
        {canApprove && piece.status === "approved" && (
          <div className="flex items-end gap-2">
            <Field label="زمان‌بندی انتشار (مثلاً 2026-12-10T10:00)">
              <Input type="datetime-local" value={sched} onChange={(e) => setSched(e.target.value)} />
            </Field>
            <button type="button" className="btn-secondary" disabled={!sched || busy}
              onClick={() => run(() => api.marketing.scheduleContent(piece.id, sched), "زمان‌بندی شد")}>
              زمان‌بندی
            </button>
          </div>
        )}
        {piece.status === "approved" && (
          <button type="button" className="btn-primary" disabled={busy}
            onClick={() => run(() => api.marketing.publishContent(piece.id), "تلاش انتشار ثبت شد")}>
            <Send size={14} aria-hidden /> انتشار حالا
          </button>
        )}
        {canWrite && piece.status !== "rejected" && (
          <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
            <p className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">
              <Shuffle size={13} className="ml-1 inline" aria-hidden /> بازاستفاده در کانال‌های دیگر
            </p>
            <p className="mb-2 text-[11px] text-slate-500">
              همین پیام برای کانال‌های انتخابی بازتنظیم می‌شود و در درگاه تأیید انسانی قرار می‌گیرد؛ ادعا یا عدد تازه‌ای اضافه نمی‌شود.
            </p>
            <div className="mb-2 flex flex-wrap gap-2">
              {Object.keys(CHANNEL_LABEL).filter((k) => k !== piece.channel_key).map((k) => (
                <label key={k} className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] dark:border-slate-700">
                  <input
                    type="checkbox"
                    className="accent-primary-600"
                    checked={targets.includes(k)}
                    onChange={(e) => setTargets((t) => (e.target.checked ? [...t, k] : t.filter((x) => x !== k)))}
                  />
                  {CHANNEL_LABEL[k] ?? k}
                </label>
              ))}
            </div>
            <button type="button" className="btn-secondary btn-sm" disabled={!targets.length || busy}
              onClick={() => run(() => api.marketing.repurpose(piece.id, targets).then(() => undefined), "نسخه‌های بازاستفاده در صف تأیید قرار گرفت")}>
              <Shuffle size={13} aria-hidden /> ساخت نسخه‌ها ({faNum(targets.length)})
            </button>
          </div>
        )}
      </div>
    </Modal>
  );
}

function PackCopyBlock({ label, text, mono }: { label: string; text: string; mono?: boolean }) {
  const { toast } = useToast();
  if (!text) return null;
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      toast(`${label} کپی شد`, "success");
    } catch {
      toast("کپی در این مرورگر مجاز نیست؛ متن را دستی انتخاب کنید", "error");
    }
  }
  return (
    <div>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold text-slate-600 dark:text-slate-300">{label}</span>
        <button type="button" className="btn-secondary btn-sm" onClick={copy}>
          <Copy size={12} aria-hidden /> کپی
        </button>
      </div>
      <pre className={`max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-2 text-[11px] leading-6 text-slate-700 dark:bg-slate-900 dark:text-slate-200 ${mono ? "font-mono" : "font-body"}`} dir="auto">
        {text}
      </pre>
    </div>
  );
}

function PublishPackPanel({ piece }: { piece: ContentPieceOut }) {
  const [pack, setPack] = useState<PublishPack | null>(null);
  const [targetDraft, setTargetDraft] = useState("");
  const [target, setTarget] = useState("");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function load(applied = target) {
    setBusy(true);
    setErr("");
    try {
      setPack(await api.marketing.publishPack(piece.id, applied));
    } catch (e) {
      setErr(e instanceof ApiError ? e.detail : "ساخت پک انتشار ناموفق بود");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn-secondary btn-sm" disabled={busy}
          onClick={() => { const next = !open; setOpen(next); if (next && !pack) load(); }}>
          <Package size={13} aria-hidden /> {pack ? "بستن/بازخوانی پک انتشار" : "پک انتشار اینستاگرام/کانال"}
        </button>
        {pack && (
          <Badge tone={pack.auto_ready ? "green" : "amber"}>
            {pack.auto_ready ? "بررسی‌های خودکار سبز" : `${faNum(pack.open_auto_issues.length)} مورد خودکار باقی مانده`}
          </Badge>
        )}
        {pack && <Badge tone="slate">{pack.channel}</Badge>}
        {pack && <Badge tone={pack.counts.over_hard ? "red" : pack.counts.over_target ? "amber" : "sky"}>
          کپشن {faNum(pack.counts.caption_chars)}/{faNum(pack.limits.caption_hard)}
        </Badge>}
      </div>
      {busy && <p className="mt-2 text-[11px] text-slate-500">در حال ساخت پک…</p>}
      {err && <p className="mt-2 text-[11px] text-rose-600">{err}</p>}
      {!open && !pack && (
        <p className="mt-1 text-[11px] text-slate-500">
          سقف نویسه، تعداد هشتگ، ابعاد تصویر، متن جایگزین و لینک ردیابی‌شدهٔ همین کانال را یک‌جا آماده می‌کند.
        </p>
      )}
      {open && pack && (
        <div className="mt-3 space-y-3">
          <p className="text-[11px] text-slate-500">
            پک از متن ذخیره‌شدهٔ همین محتوا ساخته می‌شود؛ اگر چیزی را در بالا ویرایش کردید، ابتدا «تأیید با ویرایش» را بزنید و دوباره بازخوانی کنید.
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-2 text-[11px] dark:border-slate-700">
              <p className="mb-1 font-bold text-slate-600 dark:text-slate-300">محدودیت‌های کانال</p>
              <p>قلاب قابل‌مشاهده: حداکثر {faNum(pack.limits.hook_limit)} نویسه ( فعلی {faNum(pack.counts.hook_chars)} )</p>
              <p>هشتگ: {faNum(pack.counts.hashtags)} — بازهٔ {faNum(pack.limits.hashtag_min)} تا {faNum(pack.limits.hashtag_max)} (پیشنهاد {faNum(pack.limits.hashtag_recommend)})</p>
              <p>بودجهٔ پیشنهادی متن: {faNum(pack.limits.caption_target)} نویسه</p>
              <p>ایموجی: {pack.limits.emoji}</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-2 text-[11px] dark:border-slate-700">
              <p className="mb-1 font-bold text-slate-600 dark:text-slate-300">زمان و لینک</p>
              <p className="mb-1">{pack.best_time_note}</p>
              <p className="text-slate-500">{pack.link_note}</p>
              {pack.best_time && (
                <p className="mt-1 text-slate-600 dark:text-slate-300">
                  <Clock size={11} className="ml-1 inline" aria-hidden />
                  {pack.best_time.weekday_fa} {pack.best_time.hour_label} — {faNum(pack.best_time.pieces)} انتشار با {faNum(pack.best_time.engagements)} تعامل واقعی
                </p>
              )}
            </div>
          </div>

          <div>
            <p className="mb-1 text-[11px] font-bold text-slate-600 dark:text-slate-300">
              <ImageIcon size={12} className="ml-1 inline" aria-hidden /> قالب‌های تصویر/ویدیو
            </p>
            <div className="flex flex-wrap gap-1.5">
              {pack.media.map((m) => (
                <span key={m.label} className="rounded-lg bg-slate-100 px-2 py-1 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                  {m.label}: {m.px} ({m.ratio}) — {m.note}
                </span>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <PackCopyBlock label="کپشن آماده (بدنه + CTA)" text={pack.caption} />
            {!!pack.hashtags_line && <PackCopyBlock label="خط هشتگ‌ها" text={pack.hashtags_line} />}
            <PackCopyBlock label="متن کامل برای کپی یک‌جا" text={pack.copy_text} />
            {!!pack.link.url && <PackCopyBlock label="لینک ردیابی‌شده" text={pack.link.url} mono />}
            {!!pack.first_comment && <PackCopyBlock label="کامنت اول (لینک)" text={pack.first_comment} mono />}
            {!!pack.alt_text && <PackCopyBlock label="متن جایگزین تصویر (alt)" text={pack.alt_text} />}
          </div>

          {!!pack.hook_variants.length && (
            <div>
              <p className="mb-1 text-[11px] font-bold text-slate-600 dark:text-slate-300">قلاب‌های پیشنهادی برای اسلاید/فریم اول</p>
              <ul className="space-y-1 text-[11px] text-slate-600 dark:text-slate-300">
                {pack.hook_variants.map((h) => <li key={h} className="rounded-lg bg-slate-50 px-2 py-1 dark:bg-slate-900">{h}</li>)}
              </ul>
            </div>
          )}

          {(Object.keys(pack.seo).length > 0 || Object.keys(pack.email).length > 0) && (
            <div className="grid gap-2 sm:grid-cols-2">
              {Object.keys(pack.seo).length > 0 && (
                <div className="rounded-lg border border-slate-200 p-2 text-[11px] dark:border-slate-700">
                  <p className="mb-1 font-bold text-slate-600 dark:text-slate-300">سئو</p>
                  <p>عنوان: {pack.seo.title}</p>
                  <p>اسلاگ: <span className="font-mono">{pack.seo.slug}</span></p>
                  <p>توضیح متا: {pack.seo.meta_description}</p>
                </div>
              )}
              {Object.keys(pack.email).length > 0 && (
                <div className="rounded-lg border border-slate-200 p-2 text-[11px] dark:border-slate-700">
                  <p className="mb-1 font-bold text-slate-600 dark:text-slate-300">ایمیل</p>
                  <p>موضوع ({faNum(Number(pack.email.subject_chars || 0))} نویسه): {String(pack.email.subject || "")}</p>
                  <p>پیش‌نمایش: {String(pack.email.preheader || "")}</p>
                </div>
              )}
            </div>
          )}

          <div>
            <p className="mb-1 text-[11px] font-bold text-slate-600 dark:text-slate-300">چک‌لیست آمادگی</p>
            <ul className="space-y-1">
              {pack.checklist.map((c) => (
                <li key={c.label} className="flex items-start gap-2 text-[11px]">
                  {c.ok ? (
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"><Check size={11} aria-hidden /></span>
                  ) : (
                    <span className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${c.kind === "manual" ? "bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-300" : "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300"}`}>
                      {c.kind === "manual" ? <Package size={10} aria-hidden /> : <AlertTriangle size={10} aria-hidden />}
                    </span>
                  )}
                  <span className="text-slate-700 dark:text-slate-200">
                    {c.label}
                    {c.kind === "manual" && <span className="mr-1 text-[10px] text-slate-400">(دستی)</span>}
                    {!!c.hint && <span className="mr-1 text-[10px] text-slate-500">{c.hint}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex items-end gap-2">
            <Field label="صفحهٔ مقصد لینک ردیابی (اختیاری)">
              <Input value={targetDraft} onChange={(e) => setTargetDraft(e.target.value)} placeholder="https://faya.example/services" dir="ltr" />
            </Field>
            <button type="button" className="btn-secondary btn-sm" disabled={busy}
              onClick={() => { setTarget(targetDraft.trim()); load(targetDraft.trim()); }}>
              اعمال لینک
            </button>
            <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => load()}>
              <RefreshCw size={12} aria-hidden /> بازخوانی
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------- channels
function ChannelsTab() {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const channels = useApi(() => api.marketing.listChannels(), []);
  const [creds, setCreds] = useState<MarketingChannelOut | null>(null);

  async function verify(c: MarketingChannelOut) {
    try {
      const r = await api.marketing.verifyChannel(c.id);
      toast(r.verified ? "توانایی انتشار تأیید شد" : `تأیید نشد: ${r.detail}`, r.verified ? "success" : "error");
      channels.reload();
    } catch (err) { toast(err instanceof ApiError ? err.detail : "تأیید ناموفق بود", "error"); }
  }
  async function toggle(c: MarketingChannelOut) {
    try { await api.marketing.updateChannel(c.id, { is_enabled: !c.is_enabled }); channels.reload(); }
    catch (err) { toast(err instanceof ApiError ? err.detail : "تغییر وضعیت ناموفق بود", "error"); }
  }

  if (channels.loading) return <CardSkeleton count={3} />;
  if (channels.error) return <ErrorState message={channels.error} onRetry={channels.reload} />;

  return (
    <SectionCard title="کانال‌های انتشار مالکیت‌شده"
      description="انتشار خودکار فقط پس از تأیید واقعی/آزمون توانایی publish فعال می‌شود. اعتبارنامه‌ها هرگز نمایش داده نمی‌شوند.">
      <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {channels.data!.map((c) => {
          const verified = !!c.verified_capabilities?.publish;
          return (
            <li key={c.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">{c.name_fa || c.name}</h3>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                    <span>{c.integration_kind}</span>
                    <span className="num">سقف روزانه: {faNum(c.max_items_per_day)}</span>
                    {c.credential_hint && <span>حساب: {c.credential_hint}</span>}
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <StatusPill label={verified ? "انتشار تأییدشده" : "تأییدنشده"} tone={verified ? "green" : "amber"} />
                  <StatusPill label={c.is_enabled ? "فعال" : "غیرفعال"} tone={c.is_enabled ? "sky" : "slate"} />
                </div>
              </div>
              {c.last_error && <p className="mt-2 text-[11px] text-rose-500">{c.last_error}</p>}
              {isSalesManager && (
                <div className="mt-3 flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                  <button type="button" className="btn-secondary btn-sm" onClick={() => setCreds(c)}>
                    <ShieldCheck size={13} aria-hidden /> اعتبارنامه
                  </button>
                  <button type="button" className="btn-secondary btn-sm" onClick={() => verify(c)}>
                    <ShieldCheck size={13} aria-hidden /> تست و تأیید
                  </button>
                  <Toggle checked={c.is_enabled} onChange={() => toggle(c)} label={c.is_enabled ? "فعال" : "غیرفعال"} disabled={!isSalesManager} />
                </div>
              )}
              {isAdmin && c.key === "test" && <span className="mt-2 inline-block text-[11px] text-slate-400">کانال تست — برای اعتبارسنجی خط انتشار</span>}
            </li>
          );
        })}
      </ul>
      {creds && <CredentialsModal channel={creds} onClose={() => setCreds(null)} onSaved={() => { setCreds(null); channels.reload(); }} />}
    </SectionCard>
  );
}

function CredentialsModal({ channel, onClose, onSaved }: { channel: MarketingChannelOut; onClose: () => void; onSaved: () => void }) {
  const { toast } = useToast();
  const [token, setToken] = useState("");
  const [chatId, setChatId] = useState(String(channel.config?.chat_id ?? ""));
  const [busy, setBusy] = useState(false);
  async function save() {
    if (!token.trim()) { toast("مقدار اعتبارنامه خالی است", "error"); return; }
    setBusy(true);
    try {
      const payload: Record<string, string> = channel.key === "telegram_channel" ? { bot_token: token } : { credential: token };
      if (chatId.trim()) payload.chat_id = chatId.trim();
      await api.marketing.setChannelCredentials(channel.id, payload);
      toast("اعتبارنامه ذخیره شد (رمزنگاری‌شده)", "success");
      onSaved();
    } catch (err) { toast(err instanceof ApiError ? err.detail : "ذخیره ناموفق بود", "error"); }
    finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={`اعتبارنامه — ${channel.name_fa || channel.name}`}
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>انصراف</button>
        <button type="button" className="btn-primary" onClick={save} disabled={busy}>{busy ? "در حال ذخیره…" : "ذخیره"}</button>
      </>}>
      <div className="space-y-3">
        <p className="text-[11px] text-slate-500">این مقادیر فقط برای ارسال استفاده و به‌صورت رمزنگاری‌شده ذخیره می‌شوند؛ هرگز به مدل‌ها یا لاگ ارسال نمی‌شوند.</p>
        <Field label={channel.key === "telegram_channel" ? "توکن ربات تلگرام" : "اعتبارنامه"} required>
          <Input type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="••••••••" />
        </Field>
        {channel.key === "telegram_channel" && (
          <Field label="شناسه کانال (chat_id)">
            <Input value={chatId} onChange={(e) => setChatId(e.target.value)} placeholder="@channel یا -100..." />
          </Field>
        )}
      </div>
    </Modal>
  );
}

// -------------------------------------------------------------------- nurture
function NurtureTab() {
  const { toast } = useToast();
  const { isSalesManager } = useAuth();
  const seqs = useApi(() => api.marketing.listNurtures(), []);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [goal, setGoal] = useState("engagement");
  const [busy, setBusy] = useState(false);

  async function create() {
    if (!name.trim()) { toast("نام سکوئنس الزامی است", "error"); return; }
    setBusy(true);
    try { await api.marketing.createNurture({ name, goal }); toast("سکوئنس ساخته شد", "success"); setCreating(false); setName(""); seqs.reload(); }
    catch (err) { toast(err instanceof ApiError ? err.detail : "ایجاد ناموفق بود", "error"); }
    finally { setBusy(false); }
  }

  if (seqs.loading) return <CardSkeleton count={2} />;
  if (seqs.error) return <ErrorState message={seqs.error} onRetry={seqs.reload} />;
  const items = seqs.data ?? [];

  return (
    <SectionCard title="سکوئنس‌های پرورش سرنخ"
      description="پیام‌ها زمان‌بندی‌شده و صادقانه‌اند؛ ارسال زنده همچنان در درگاه انسانی می‌ماند."
      actions={isSalesManager ? <button type="button" className="btn-primary btn-sm" onClick={() => setCreating(true)}><Plus size={14} aria-hidden /> سکوئنس جدید</button> : undefined}>
      {!items.length ? (
        <EmptyState title="سکوئنسی تعریف نشده" icon={<Send size={38} strokeWidth={1.25} aria-hidden />} />
      ) : (
        <ul className="space-y-2">
          {items.map((s: NurtureSequenceOut) => (
            <li key={s.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
              <span className="font-bold text-slate-800 dark:text-slate-100">{s.name}</span>
              <div className="flex items-center gap-2">
                <Badge tone="indigo">{s.goal}</Badge>
                <span className="num text-slate-400">{faNum(s.steps.length)} گام</span>
                <StatusPill label={s.is_active ? "فعال" : "غیرفعال"} tone={s.is_active ? "green" : "slate"} />
                <span className="num text-slate-500">ثبت‌نام: {faNum(s.enrollments)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}

      <Modal open={creating} onClose={() => setCreating(false)} title="سکوئنس پرورش جدید"
        footer={<>
          <button type="button" className="btn-secondary" onClick={() => setCreating(false)} disabled={busy}>انصراف</button>
          <button type="button" className="btn-primary" onClick={create} disabled={busy}>{busy ? "در حال ذخیره…" : "ایجاد"}</button>
        </>}>
        <div className="space-y-3">
          <Field label="نام" required><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="هدف">
            <select className="input" value={goal} onChange={(e) => setGoal(e.target.value)}>
              <option value="engagement">تعامل</option>
              <option value="education">آموزش</option>
              <option value="reactivation">فعال‌سازی مجدد</option>
              <option value="offer">پیشنهاد</option>
            </select>
          </Field>
          <p className="text-[11px] text-slate-500">گام‌های پیش‌فرض (۰/۴/۱۰ روز) به‌صورت خودکار ساخته می‌شوند.</p>
        </div>
      </Modal>
    </SectionCard>
  );
}

const ANGLE_LABEL: Record<string, string> = {
  problem_solution: "مسئله‌محور",
  how_to: "راهنما",
  myth_bust: "باور غلط",
  case: "نمونهٔ واقعی",
  offer: "معرفی خدمت",
};

function CountChip({ label, n, tone }: { label: string; n: number; tone: "slate" | "amber" | "green" | "violet" }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 px-2.5 py-0.5 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
      <span className={`inline-block h-2 w-2 rounded-full ${tone === "green" ? "bg-emerald-500" : tone === "amber" ? "bg-amber-500" : tone === "violet" ? "bg-violet-500" : "bg-slate-400"}`} aria-hidden />
      {label}: <span className="num font-bold">{faNum(n)}</span>
    </span>
  );
}

// -------------------------------------------------------------------- calendar
function CalendarTab() {
  const { toast } = useToast();
  const { isSalesManager } = useAuth();
  const campaigns = useApi(() => api.marketing.listCampaigns(), []);
  const [filterCampaign, setFilterCampaign] = useState<number | null>(null);
  const view = useApi(
    () => api.marketing.calendar(filterCampaign ? { campaign_id: filterCampaign } : {}),
    [filterCampaign],
  );
  const [planning, setPlanning] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  async function runAct(key: string, fn: () => Promise<unknown>, msg: string) {
    setBusy(key);
    try {
      await fn();
      toast(msg, "success");
      view.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  if (view.loading) return <CardSkeleton count={3} />;
  if (view.error) return <ErrorState message={view.error} onRetry={view.reload} />;
  const data: CalendarView = view.data ?? { from: "", to: "", counts: {}, slots: [] };
  const byDate = new Map<string, CalendarSlotRow[]>();
  for (const s of data.slots) {
    const d = s.slot_date.slice(0, 10);
    if (!byDate.has(d)) byDate.set(d, []);
    byDate.get(d)!.push(s);
  }

  return (
    <div className="space-y-5">
      <SectionCard
        title="تقویم محتوایی"
        description="برنامهٔ انتشار پیش‌رو بر پایهٔ ریتم هر کمپین. پرکردن اسلات فقط پیش‌نویس می‌سازد و در درگاه تأیید انسانی می‌ماند؛ اینجا هیچ انتشار خودکاری انجام نمی‌شود."
        actions={
          isSalesManager ? (
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary btn-sm" onClick={() => setPlanning(true)} disabled={busy !== null}>
                <CalendarPlus size={14} aria-hidden /> برنامه‌ریزی
              </button>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => runAct("fill", () => api.marketing.fillDueCalendar(filterCampaign ? { campaign_id: filterCampaign } : {}), "پیش‌نویس اسلات‌های خالی ساخته شد")}
                disabled={busy !== null}
              >
                <Plus size={14} aria-hidden /> پرکردن اسلات‌های خالی
              </button>
              <button type="button" className="btn-secondary btn-sm" onClick={() => runAct("sync", () => api.marketing.syncCalendar(), "وضعیت اسلات‌ها همگام شد")} disabled={busy !== null}>
                <RefreshCw size={14} aria-hidden /> همگام‌سازی
              </button>
            </div>
          ) : undefined
        }
      >
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <select
            className="input h-9 w-auto text-xs"
            value={filterCampaign ?? ""}
            onChange={(e) => setFilterCampaign(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">همه کمپین‌ها</option>
            {(campaigns.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <CountChip label="خالی" n={data.counts.empty ?? 0} tone="slate" />
          <CountChip label="پیش‌نویس" n={data.counts.filled ?? 0} tone="amber" />
          <CountChip label="زمان‌بندی" n={data.counts.scheduled ?? 0} tone="violet" />
          <CountChip label="منتشرشده" n={data.counts.published ?? 0} tone="green" />
        </div>

        {!byDate.size ? (
          <EmptyState
            title="برنامه‌ای برای این بازه ثبت نشده"
            description="با «برنامه‌ریزی»، اسلات‌های انتشار را بر اساس ریتم کمپین بچینید."
            icon={<CalendarDays size={38} strokeWidth={1.25} aria-hidden />}
          />
        ) : (
          <div className="space-y-4">
            {Array.from(byDate.entries()).map(([date, slots]) => (
              <div key={date}>
                <h4 className="num mb-2 text-xs font-bold text-slate-500 dark:text-slate-400">{date}</h4>
                <ul className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                  {slots.map((s) => (
                    <li key={s.id} className="rounded-xl border border-slate-200 p-3 text-xs dark:border-slate-800">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="font-bold text-slate-800 dark:text-slate-100">
                            {CHANNEL_LABEL[s.channel_key] ?? s.channel_key}
                          </span>
                          <span className="mr-2 text-[11px] text-slate-400">{s.campaign_name}</span>
                        </div>
                        <StatusPill label={SLOT_STATUS_LABEL[s.status] ?? s.status} tone={SLOT_STATUS_TONE[s.status] ?? "slate"} />
                      </div>
                      {s.piece_title && <p className="mt-1 line-clamp-2 text-[11px] text-slate-500">{s.piece_title}</p>}
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                        {s.angle && <Badge tone="indigo">{ANGLE_LABEL[s.angle] ?? s.angle}</Badge>}
                        {s.piece_status && (
                          <Badge tone="slate">محتوا: {CONTENT_STATUS_LABEL[s.piece_status] ?? s.piece_status}</Badge>
                        )}
                      </div>
                      {isSalesManager && (
                        <div className="mt-2 flex justify-end gap-2">
                          {s.status === "empty" && (
                            <button
                              type="button"
                              className="btn-secondary btn-sm"
                              onClick={() => runAct(`fill-${s.id}`, () => api.marketing.fillCalendarSlot(s.id), "پیش‌نویس اسلات ساخته شد")}
                              disabled={busy !== null}
                            >
                              <Plus size={13} aria-hidden /> تولید پیش‌نویس
                            </button>
                          )}
                          {s.status !== "published" && s.status !== "cancelled" && (
                            <button
                              type="button"
                              className="btn-secondary btn-sm text-rose-600 dark:text-rose-400"
                              onClick={() => runAct(`cancel-${s.id}`, () => api.marketing.cancelCalendarSlot(s.id), "اسلات لغو شد")}
                              disabled={busy !== null}
                            >
                              <Trash2 size={13} aria-hidden /> لغو
                            </button>
                          )}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </SectionCard>

      {planning && (
        <PlanModal
          campaigns={(campaigns.data ?? []).filter((c) => c.status === "active" || c.status === "draft")}
          onClose={() => setPlanning(false)}
          onDone={() => {
            setPlanning(false);
            view.reload();
          }}
        />
      )}
    </div>
  );
}

function PlanModal({
  campaigns,
  onClose,
  onDone,
}: {
  campaigns: MarketingCampaignOut[];
  onClose: () => void;
  onDone: () => void;
}) {
  const { toast } = useToast();
  const [campaignId, setCampaignId] = useState<number>(campaigns[0]?.id ?? 0);
  const [days, setDays] = useState<number>(21);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!campaignId) {
      toast("یک کمپین انتخاب کنید", "error");
      return;
    }
    setBusy(true);
    try {
      const r = await api.marketing.planCalendar({ campaign_id: campaignId, days });
      toast(`${faNum(r.planned)} اسلات برنامه‌ریزی شد`, "success");
      onDone();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "برنامه‌ریزی ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title="برنامه‌ریزی تقویم محتوا"
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>انصراف</button>
          <button type="button" className="btn-primary" onClick={submit} disabled={busy}>
            {busy ? "در حال برنامه‌ریزی…" : "ایجاد اسلات‌ها"}
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="کمپین" required>
          <select className="input" value={campaignId} onChange={(e) => setCampaignId(Number(e.target.value))}>
            {!campaigns.length && <option value={0}>کمپین فعال/پیش‌نویسی نیست</option>}
            {campaigns.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </Field>
        <Field label={`افق برنامه‌ریزی (روز): ${faNum(days)}`}>
          <Input type="number" value={days} onChange={(e) => setDays(Number(e.target.value) || 1)} />
        </Field>
        <p className="text-[11px] text-slate-500">
          اسلات‌ها روی فاصلهٔ تولید (ریتم) همان کمپین چیده می‌شوند و در این مرحله فقط «خالی» می‌مانند؛ تولید محتوا را با دکمهٔ «پرکردن اسلات‌های خالی» یا تک‌تک انجام می‌دهید.
        </p>
      </div>
    </Modal>
  );
}

const REC_TONE: Record<string, "amber" | "green" | "sky" | "slate"> = {
  action: "amber", win: "green", info: "sky",
};

function AngleTable({ rows }: { rows: AnglePerf[] }) {
  if (!rows.length) {
    return (
      <p className="text-[11px] text-slate-500">
        هنوز متریک واقعی برای هیچ زاویه‌ای وارد نشده است. با «واردات متریک» داده‌های بازدید/کلیک/سرنخ را بارگذاری کنید تا اولویت‌بندی خودکار فعال شود.
      </p>
    );
  }
  return (
    <div className="overflow-auto">
      <table className="w-full text-right text-[11px]">
        <thead className="text-slate-400">
          <tr>
            <th className="p-1.5 font-medium">زاویه</th>
            <th className="p-1.5 font-medium">بازدید</th>
            <th className="p-1.5 font-medium">کلیک</th>
            <th className="p-1.5 font-medium">نرخ کلیک</th>
            <th className="p-1.5 font-medium">تعامل</th>
            <th className="p-1.5 font-medium">سرنخ</th>
            <th className="p-1.5 font-medium">نمونه</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.angle} className="border-t border-slate-100 dark:border-slate-800">
              <td className="p-1.5 font-bold text-slate-700 dark:text-slate-200">{ANGLE_LABEL[r.angle] ?? r.angle}</td>
              <td className="num p-1.5">{faNum(r.impressions)}</td>
              <td className="num p-1.5">{faNum(r.clicks)}</td>
              <td className="num p-1.5">{faNum(r.ctr_pct)}٪</td>
              <td className="num p-1.5">{faNum(r.engagements)}</td>
              <td className="num p-1.5">{faNum(r.leads)}</td>
              <td className="num p-1.5 text-slate-400">{faNum(r.samples)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MetricsImportBox({ onDone }: { onDone: () => void }) {
  const { toast } = useToast();
  const [csv, setCsv] = useState("");
  const [result, setResult] = useState<MetricImportResult | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(dryRun: boolean) {
    if (!csv.trim()) { toast("متن CSV را وارد کنید", "error"); return; }
    setBusy(true);
    try {
      const r = await api.marketing.importMetrics({ csv, dry_run: dryRun });
      setResult(r);
      if (!dryRun) { toast(`${faNum(r.accepted)} سطر وارد شد`, "success"); onDone(); }
      else toast(`${faNum(r.accepted)} سطر معتبر، ${faNum(r.rejected)} نامعتبر`, "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "واردات ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-[11px] text-slate-500">
        خروجی واقعی داشبورد کانال را بچسبانید. ستون‌های پذیرفته: هر یک از <code className="num">campaign_id</code>/
        <code className="num">content_piece_id</code>/<code className="num">channel_key</code> و
        <code className="num">impressions,clicks,engagements,leads,mqls</code>. فقط اعداد واقعی ثبت می‌شوند؛ سطرهای نامعتبر رد گزارش می‌شوند.
      </p>
      <textarea
        className="input num min-h-[6rem] font-mono text-[11px]"
        dir="ltr"
        placeholder={"content_piece_id,impressions,clicks,leads\n12,1500,60,3"}
        value={csv}
        onChange={(e) => setCsv(e.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => submit(true)}>
          <Upload size={13} aria-hidden /> پیش‌نمایش اعتبارسنجی
        </button>
        <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => submit(false)}>
          <Upload size={13} aria-hidden /> ثبت متریک‌ها
        </button>
      </div>
      {result && (
        <div className="rounded-lg border border-slate-200 p-2 text-[11px] dark:border-slate-800">
          <span className="num text-emerald-600 dark:text-emerald-400">{faNum(result.accepted)} پذیرفته</span>
          {" · "}
          <span className="num text-rose-500">{faNum(result.rejected)} رد</span>
          {result.dry_run && <span className="mr-1 text-slate-400">(پیش‌نمایش، بدون ذخیره)</span>}
          {!!result.errors.length && (
            <ul className="mt-1 space-y-0.5 text-rose-500">
              {result.errors.slice(0, 8).map((e, i) => (
                <li key={i} className="num">سطر {faNum(e.row)}: {e.reason}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function ReportsTab() {
  const { isSalesManager } = useAuth();
  const summary = useApi(() => api.marketing.reportsSummary(), []);
  const [sel, setSel] = useState<number | null>(null);
  const report = useApi(
    () => (sel ? api.marketing.reportCampaign(sel) : Promise.resolve(null as CampaignReport | null)),
    [sel],
  );

  if (summary.loading) return <CardSkeleton count={3} />;
  if (summary.error) return <ErrorState message={summary.error} onRetry={summary.reload} />;
  const data: ReportsSummary = summary.data ?? { campaigns: [], angles: [], engagement: { impressions: 0, clicks: 0, engagements: 0, leads: 0, mqls: 0, ctr_pct: 0 }, generated_at: "" };
  const rep: CampaignReport | null = report.data ?? null;

  return (
    <div className="space-y-5">
      <HealthPanel onDone={() => { summary.reload(); report.reload(); }} />
      <SectionCard
        title="خلاصه عملکرد خط بازاریابی"
        description="همهٔ اعداد فقط از رکوردهای واقعی (محتوا، توزیع، متریک‌های واردشده) ساخته می‌شوند؛ هیچ بازدیدی از خود ساخته نمی‌شود."
      >
        <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Stat label="کمپین‌ها" value={data.campaigns.length} />
          <Stat label="بازدید (ثبت‌شده)" value={data.engagement.impressions} />
          <Stat label="نرخ کلیک %" value={data.engagement.ctr_pct} decimals />
          <Stat label="سرنخ" value={data.engagement.leads} />
        </div>
        <div className="mb-4 space-y-2">
          {data.campaigns.length ? data.campaigns.map((c) => (
            <button
              type="button"
              key={c.id}
              onClick={() => setSel(c.id)}
              className={`flex w-full items-center justify-between rounded-xl border p-2.5 text-right text-xs transition-colors ${
                sel === c.id ? "border-primary-500 bg-primary-50 dark:bg-primary-950/30" : "border-slate-200 hover:border-slate-300 dark:border-slate-800"
              }`}
            >
              <span className="flex items-center gap-2">
                <span className="font-bold text-slate-800 dark:text-slate-100">{c.name}</span>
                <StatusPill label={CAMPAIGN_STATUS_LABEL[c.status] ?? c.status} tone={c.status === "active" ? "green" : "slate"} />
              </span>
              <span className="num flex items-center gap-2 text-[11px] text-slate-500">
                <span>{faNum(c.published)}/{faNum(c.goal_pieces)} منتشر</span>
                {c.awaiting_approval > 0 && <Badge tone="amber">{faNum(c.awaiting_approval)} در انتظار</Badge>}
              </span>
            </button>
          )) : <p className="text-[11px] text-slate-500">کمپینی وجود ندارد.</p>}
        </div>
        <div>
          <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">
            <BarChart3 size={13} className="ml-1 inline" aria-hidden /> رتبهٔ زاویه‌ها (کل)
          </h4>
          <AngleTable rows={data.angles} />
        </div>
      </SectionCard>

      {sel && (report.loading ? <CardSkeleton count={2} /> : report.error ? (
        <ErrorState message={report.error} onRetry={report.reload} />
      ) : rep && (
        <SectionCard title={`گزارش کمپین — ${rep.campaign.name}`} description={`زمان تولید گزارش: ${rep.generated_at.slice(0, 16).replace("T", " ")}`}>
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label="تولیدشده" value={rep.progress.pieces_produced} />
            <Stat label="منتشرشده" value={rep.funnel.published} />
            <Stat label={`سرنخ (هدف ${faNum(rep.progress.goal_leads || 0)})`} value={rep.progress.leads} />
            <Stat label="اسلات پیش‌رو" value={rep.calendar.counts.scheduled + rep.calendar.counts.empty + rep.calendar.counts.filled} />
          </div>

          <div className="mb-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">کانال‌ها</h4>
              <ul className="space-y-1 text-[11px]">
                {rep.channels.map((ch) => (
                  <li key={ch.channel} className="flex items-center justify-between rounded-lg border border-slate-200 px-2 py-1 dark:border-slate-800">
                    <span>{CHANNEL_LABEL[ch.channel] ?? ch.channel}</span>
                    <span className="num text-slate-500">{faNum(ch.published)}/{faNum(ch.pieces)}</span>
                  </li>
                ))}
                {!rep.channels.length && <li className="text-slate-400">محتوایی برای این کمپین نیست.</li>}
              </ul>
            </div>
            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">زاویه‌ها</h4>
              <AngleTable rows={rep.angles} />
            </div>
          </div>

          <div>
            <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">توصیه‌ها</h4>
            <ul className="space-y-1.5">
              {rep.recommendations.map((r, i) => (
                <li key={i} className="flex items-start gap-2 text-[11px]">
                  <Badge tone={REC_TONE[r.level] ?? "slate"}>{r.level}</Badge>
                  <span className="text-slate-600 dark:text-slate-300">{r.text}</span>
                </li>
              ))}
            </ul>
          </div>
        </SectionCard>
      ))}

      {isSalesManager && (
        <SectionCard title="واردات متریک (CSV)" description="برای فعال‌شدن یادگیری زاویه و گزارش‌های واقعی. داده‌ها عیناً ثبت می‌شوند؛ چیزی ساخته نمی‌شود.">
          <MetricsImportBox onDone={() => { summary.reload(); report.reload(); }} />
        </SectionCard>
      )}

      <TimingPanel />
      <SchedulerPanel />
      <DigestPanel />
      <PerformancePanel campaignId={sel} />
      <LinksPanel campaigns={data.campaigns} />
    </div>
  );
}

function ChipsInput({ items, onChange }: { items: string[]; onChange: (v: string[]) => void }) {
  const [draft, setDraft] = useState("");
  function add() { const v = draft.trim(); if (v && !items.includes(v)) onChange([...items, v]); setDraft(""); }
  return (
    <div className="flex flex-wrap gap-1.5 rounded-lg border border-slate-300 bg-white p-2 dark:border-slate-700 dark:bg-slate-950">
      {items.map((it) => (
        <span key={it} className="inline-flex items-center gap-1 rounded-full bg-primary-50 px-2.5 py-1 text-[11px] text-primary-700 dark:bg-primary-900/40 dark:text-primary-300">
          {it}
          <button type="button" onClick={() => onChange(items.filter((x) => x !== it))} aria-label={`حذف ${it}`}><X size={12} aria-hidden /></button>
        </span>
      ))}
      <input value={draft} onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
        onBlur={add} placeholder="تایپ و Enter…" className="min-w-[8rem] flex-1 bg-transparent px-1 text-xs focus:outline-none" />
    </div>
  );
}

// ------------------------------------------------------------------ ideas backlog
function IdeasTab() {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const canWrite = isSalesManager || isAdmin;
  const campaigns = useApi(() => api.marketing.listCampaigns(), []);
  const [status, setStatus] = useState("");
  const ideas = useApi(() => api.marketing.ideas({ status, limit: 150 }), [status]);
  const [creating, setCreating] = useState(false);
  const [produce, setProduce] = useState<ContentIdeaRow | null>(null);
  const [busy, setBusy] = useState(false);

  async function scan() {
    setBusy(true);
    try {
      const r = await api.marketing.scanIdeas();
      toast(`${faNum(r.created.opportunity)} ایده از فرصت، ${faNum(r.created.keyword)} از کلیدواژه افزوده شد`, "success");
      ideas.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "اسکن ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  async function dismiss(i: ContentIdeaRow) {
    try {
      await api.marketing.setIdeaStatus(i.id, "dismissed");
      toast("ایده رد شد", "success");
      ideas.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error");
    }
  }

  async function rescore() {
    setBusy(true);
    try {
      const r = await api.marketing.scoreIdeas();
      toast(`${faNum(r.updated.opportunity)} ایده از فرصت، ${faNum(r.updated.keyword)} از کلیدواژه دوباره اولویت‌بندی شد`, "success");
      ideas.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "امتیازدهی ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  async function autoQueue() {
    setBusy(true);
    try {
      const r = await api.marketing.autoQueueIdeas({ n: 5 });
      toast(r.count ? `${faNum(r.count)} ایدهٔ برتر به صف افزوده شد` : "ایدهٔ جدیدی برای صف‌گذاری نبود", "success");
      ideas.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "صف‌گذاری ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  if (ideas.loading) return <CardSkeleton count={3} />;
  if (ideas.error) return <ErrorState message={ideas.error} onRetry={ideas.reload} />;
  const data: IdeaList = ideas.data ?? { counts: { new: 0, queued: 0, used: 0, dismissed: 0, total: 0 }, ideas: [] };
  const list = data.ideas;

  return (
    <div className="space-y-5">
      <SectionCard
        title="بک‌لاگ ایده‌های محتوا"
        description="ایده‌ها از سیگنال‌های واقعی (فرصت‌های تازه و کلیدواژه‌های فعال) برداشت می‌شوند. تبدیل ایده به محتوا همان درگاه کیفیت و تأیید انسانی را می‌گذراند؛ اینجا هیچ محتوایی منتشر نمی‌شود."
        actions={canWrite ? (
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary btn-sm" onClick={scan} disabled={busy}>
              <RefreshCw size={13} aria-hidden /> {busy ? "در حال پردازش…" : "اسکن منابع"}
            </button>
            <button type="button" className="btn-secondary btn-sm" onClick={rescore} disabled={busy}>
              <BarChart3 size={13} aria-hidden /> امتیازدهی مجدد
            </button>
            <button type="button" className="btn-secondary btn-sm" onClick={autoQueue} disabled={busy}>
              <CalendarClock size={13} aria-hidden /> صف‌گذاری خودکار
            </button>
            <button type="button" className="btn-primary btn-sm" onClick={() => setCreating(true)}>
              <Plus size={13} aria-hidden /> ایده دستی
            </button>
          </div>
        ) : undefined}
      >
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <select className="input h-9 w-auto text-xs" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">همه وضعیت‌ها</option>
            <option value="new">جدید</option>
            <option value="queued">در صف</option>
            <option value="used">تبدیل‌شده</option>
            <option value="dismissed">ردشده</option>
          </select>
          <CountChip label="جدید" n={data.counts.new} tone="violet" />
          <CountChip label="در صف" n={data.counts.queued} tone="amber" />
          <CountChip label="تبدیل‌شده" n={data.counts.used} tone="green" />
        </div>

        {!list.length ? (
          <EmptyState
            title="ایده‌ای ثبت نشده"
            description="با «اسکن منابع» ایده‌ها را از فرصت‌ها و کلیدواژه‌ها برداشت کنید یا یک ایده دستی بیفزایید."
            icon={<Lightbulb size={38} strokeWidth={1.25} aria-hidden />}
          />
        ) : (
          <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {list.map((i) => (
              <li key={i.id} className="rounded-xl border border-slate-200 p-3 text-xs dark:border-slate-800">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-bold text-slate-800 dark:text-slate-100">{i.title}</h3>
                  <StatusPill label={IDEA_STATUS_LABEL[i.status] ?? i.status} tone={IDEA_STATUS_TONE[i.status] ?? "slate"} />
                </div>
                {i.summary && <p className="mt-1 line-clamp-2 text-[11px] text-slate-500">{i.summary}</p>}
                <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                  <Badge tone="indigo">منبع: {IDEA_SOURCE_LABEL[i.source] ?? i.source}</Badge>
                  {i.category && <Badge tone="slate">{i.category}</Badge>}
                  {i.priority > 0 && <span className="num text-slate-400">اولویت {faNum(i.priority)}</span>}
                </div>
                {canWrite && (i.status === "new" || i.status === "queued") && (
                  <div className="mt-2 flex justify-end gap-2 border-t border-slate-100 pt-2 dark:border-slate-800">
                    <button type="button" className="btn-secondary btn-sm" onClick={() => setProduce(i)}>
                      <Lightbulb size={13} aria-hidden /> تبدیل به پیش‌نویس
                    </button>
                    <button type="button" className="btn-secondary btn-sm text-rose-600 dark:text-rose-400" onClick={() => dismiss(i)}>
                      <X size={13} aria-hidden /> رد
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {creating && (
        <IdeaFormModal
          campaigns={campaigns.data ?? []}
          onClose={() => setCreating(false)}
          onSaved={() => { setCreating(false); ideas.reload(); }}
        />
      )}
      {produce && (
        <IdeaProduceModal
          idea={produce}
          campaigns={campaigns.data ?? []}
          onClose={() => setProduce(null)}
          onDone={() => { setProduce(null); ideas.reload(); }}
        />
      )}
    </div>
  );
}

function IdeaFormModal({
  campaigns, onClose, onSaved,
}: { campaigns: MarketingCampaignOut[]; onClose: () => void; onSaved: () => void }) {
  const { toast } = useToast();
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [category, setCategory] = useState("");
  const [channelKey, setChannelKey] = useState("test");
  const [campaignId, setCampaignId] = useState<number | "">(campaigns[0]?.id ?? "");
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!title.trim()) { toast("عنوان ایده الزامی است", "error"); return; }
    setBusy(true);
    try {
      await api.marketing.createIdea({
        title, summary, category, channel_key: channelKey,
        campaign_id: campaignId === "" ? null : campaignId,
      });
      toast("ایده افزوده شد", "success");
      onSaved();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ایجاد ایده ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  return (
    <Modal open onClose={onClose} title="ایدهٔ محتوایی جدید"
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>انصراف</button>
        <button type="button" className="btn-primary" onClick={save} disabled={busy}>{busy ? "در حال ذخیره…" : "افزودن"}</button>
      </>}>
      <div className="space-y-3">
        <Field label="عنوان ایده" required>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="خلاصه / زاویه">
          <textarea className="input min-h-[5rem] font-body" dir="rtl" value={summary} onChange={(e) => setSummary(e.target.value)} />
        </Field>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label="دسته">
            <Input value={category} onChange={(e) => setCategory(e.target.value)} placeholder="مثلاً نرم‌افزار" />
          </Field>
          <Field label="کانال پیشنهادی">
            <select className="input" value={channelKey} onChange={(e) => setChannelKey(e.target.value)}>
              {Object.keys(CHANNEL_LABEL).map((k) => <option key={k} value={k}>{CHANNEL_LABEL[k]}</option>)}
            </select>
          </Field>
          <Field label="کمپین (اختیاری)">
            <select className="input" value={campaignId} onChange={(e) => setCampaignId(e.target.value ? Number(e.target.value) : "")}>
              <option value="">بدون کمپین</option>
              {campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </Field>
        </div>
      </div>
    </Modal>
  );
}

function IdeaProduceModal({
  idea, campaigns, onClose, onDone,
}: { idea: ContentIdeaRow; campaigns: MarketingCampaignOut[]; onClose: () => void; onDone: () => void }) {
  const { toast } = useToast();
  const [campaignId, setCampaignId] = useState<number>(idea.campaign_id ?? campaigns[0]?.id ?? 0);
  const [channelKey, setChannelKey] = useState<string>(idea.channel_key || "test");
  const [busy, setBusy] = useState(false);

  async function produce() {
    if (!campaignId) { toast("یک کمپین انتخاب کنید", "error"); return; }
    setBusy(true);
    try {
      await api.marketing.produceIdea(idea.id, { campaign_id: campaignId, channel_key: channelKey });
      toast("پیش‌نویس از ایده ساخته شد و در صف تأیید انسانی قرار گرفت", "success");
      onDone();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "تولید ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  return (
    <Modal open onClose={onClose} title={`تبدیل ایده به محتوا — ${idea.title}`}
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>انصراف</button>
        <button type="button" className="btn-primary" onClick={produce} disabled={busy}>{busy ? "در حال تولید…" : "ساخت پیش‌نویس"}</button>
      </>}>
      <div className="space-y-3">
        <p className="text-[11px] text-slate-500">
          این ایده به‌عنوان موضوع محوری به موتور محلی داده می‌شود؛ خروجی از همان درگاه کیفیت عبور کرده و در «در انتظار تأیید» می‌ماند. منتشر نخواهد شد مگر انسان تأیید کند.
        </p>
        <Field label="کمپین" required>
          <select className="input" value={campaignId} onChange={(e) => setCampaignId(Number(e.target.value))}>
            {!campaigns.length && <option value={0}>کمپینی نیست</option>}
            {campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        <Field label="کانال انتشار" required>
          <select className="input" value={channelKey} onChange={(e) => setChannelKey(e.target.value)}>
            {Object.keys(CHANNEL_LABEL).map((k) => <option key={k} value={k}>{CHANNEL_LABEL[k]}</option>)}
          </select>
        </Field>
      </div>
    </Modal>
  );
}

// ------------------------------------------------------------- best time to post
function TimingPanel() {
  const timing = useApi(() => api.marketing.timing(), []);
  if (timing.loading) return <CardSkeleton count={1} />;
  if (timing.error) return <ErrorState message={timing.error} onRetry={timing.reload} />;
  const data: TimingInsights = timing.data ?? { has_data: false, timezone: "", min_pieces: 1, windows: [], channels: [], note: "" };

  return (
    <SectionCard
      title="بهترین زمان انتشار"
      description="پنجره‌ها فقط از انتشارهای واقعی که برایشان متریک ثبت شده استخراج می‌شوند؛ با دادهٔ ناکافی، پیشنهادی ساخته نمی‌شود."
    >
      {!data.has_data ? (
        <p className="text-[11px] text-slate-500">{data.note || "داده‌ای برای پیشنهاد زمان انتشار موجود نیست."}</p>
      ) : (
        <>
          <p className="num mb-2 text-[11px] text-slate-400">منطقه زمانی محاسبه: {data.timezone}</p>
          <ul className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
            {data.windows.map((w, i) => (
              <li key={`${w.channel_key}-${w.weekday}-${w.hour}-${i}`} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-700 dark:text-slate-200">{CHANNEL_LABEL[w.channel_key] ?? w.channel_key}</span>
                  <Badge tone={i === 0 ? "green" : "slate"}>#{faNum(i + 1)}</Badge>
                </div>
                <div className="mt-1 flex items-center gap-1 text-slate-600 dark:text-slate-300">
                  <Clock size={12} aria-hidden />
                  <span>{w.weekday_fa} — {w.hour_label}</span>
                </div>
                <div className="num mt-1 flex flex-wrap gap-2 text-[10px] text-slate-400">
                  <span>تعامل {faNum(w.engagements)}</span>
                  <span>سرنخ {faNum(w.leads)}</span>
                  <span>نمونه {faNum(w.pieces)}</span>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </SectionCard>
  );
}

// ------------------------------------------------------------------- weekly digest
function DigestPanel() {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const canWrite = isSalesManager || isAdmin;
  const digest = useApi(() => api.marketing.digestPreview(), []);
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    try {
      const r = await api.marketing.sendDigest();
      toast(`خلاصهٔ هفتگی برای ${faNum(r.sent)} نفر ارسال شد`, "success");
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ارسال ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  if (digest.loading) return <CardSkeleton count={1} />;
  if (digest.error) return <ErrorState message={digest.error} onRetry={digest.reload} />;
  const data: DigestPreview = digest.data ?? { title: "", body: "", stats: {} as DigestPreview["stats"] };

  return (
    <SectionCard
      title="خلاصهٔ هفتگی بازاریابی"
      description="هر شنبه ۹:۰۰ (زمان تهران) به‌صورت خودکار برای مدیر فروش و مدیران ارسال می‌شود. فقط شمارندهای واقعی؛ پیش‌نمایش زیر را می‌توانید همین حالا دستی بفرستید."
      actions={canWrite ? (
        <button type="button" className="btn-primary btn-sm" onClick={send} disabled={busy}>
          <Mail size={13} aria-hidden /> {busy ? "در حال ارسال…" : "ارسال خلاصه"}
        </button>
      ) : undefined}
    >
      <h4 className="text-xs font-bold text-slate-700 dark:text-slate-200">{data.title}</h4>
      <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-[11px] leading-6 text-slate-600 dark:bg-slate-900 dark:text-slate-300" dir="rtl">
        {data.body}
      </pre>
    </SectionCard>
  );
}

// ------------------------------------------------------------------- timing-aware scheduler
function SchedulerPanel() {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const canWrite = isSalesManager || isAdmin;
  const status = useApi(() => api.marketing.schedulerStatus(), []);
  const preview = useApi(() => api.marketing.schedulerPreview({ horizon_days: 21, limit: 30 }), []);
  const [busy, setBusy] = useState(false);

  async function applyPlan() {
    setBusy(true);
    try {
      const r = await api.marketing.schedulerPlan({ horizon_days: 21, limit: 30 });
      toast(`زمان‌بندی ${faNum(r.scheduled)} محتوای تأییدشده اعمال شد`, "success");
      preview.reload();
      status.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "زمان‌بندی ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  if (status.loading || preview.loading) return <CardSkeleton count={1} />;
  if (status.error || preview.error) return <ErrorState message={status.error || preview.error || ""} onRetry={preview.reload} />;
  const st: SchedulerStatus = status.data ?? { pending_count: 0, pending: [], channels: [], has_timing_data: false, timezone: "" };
  const pv: SchedulerPreview = preview.data ?? { from: "", to: "", timezone: "", counts: { proposed: 0, beyond_horizon: 0 }, items: [] };
  const proposed = pv.items.filter((it) => it.status === "proposed");

  return (
    <SectionCard
      title="زمان‌بندی هوشمند انتشار"
      description="محتوای تأییدشده را روی پنجره‌های زمانیِ واقعی (و در نبود داده، یک پیش‌فرض خنثی) زمان‌بندی می‌کند. این‌جا هیچ محتوایی تأیید یا منتشر نمی‌شود؛ درگاه تأیید انسانی و درگاه راستی‌آزمایی کانال دست‌نخورده می‌مانند."
      actions={canWrite ? (
        <button type="button" className="btn-primary btn-sm" onClick={applyPlan} disabled={busy || proposed.length === 0}>
          <Wand2 size={13} aria-hidden /> {busy ? "در حال اعمال…" : "اعمال زمان‌بندی"}
        </button>
      ) : undefined}
    >
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
        <Badge tone="sky">{faNum(st.pending_count)} محتوای تأییدشده در انتظار زمان‌بندی</Badge>
        <Badge tone={st.has_timing_data ? "green" : "amber"}>
          {st.has_timing_data ? "پنجرهٔ زمانی واقعی در دسترس" : "بدون دادهٔ زمانی → پیش‌فرض خنثی"}
        </Badge>
        {pv.timezone ? <span className="num">منطقه زمانی: {pv.timezone}</span> : null}
      </div>
      {proposed.length === 0 ? (
        <p className="text-[11px] text-slate-500">محتوای تأییدشده‌ای که هنوز زمان‌بندی نشده باشد وجود ندارد.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {proposed.map((it) => (
            <li key={it.piece_id} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-bold text-slate-700 dark:text-slate-200">{it.title}</span>
                <Badge tone={it.basis === "timing" ? "green" : "slate"}>
                  {it.basis === "timing" ? "بر پایهٔ داده" : "پیش‌فرض"}
                </Badge>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-slate-600 dark:text-slate-300">
                <span className="inline-flex items-center gap-1">
                  <CalendarClock size={12} aria-hidden />
                  {it.window ? `${it.window.weekday_fa} — ${it.window.hour_label}` : (it.when ? new Date(it.when).toLocaleString("fa-IR") : "")}
                </span>
                <Badge tone="violet">{CHANNEL_LABEL[it.channel_key] ?? it.channel_key}</Badge>
              </div>
            </li>
          ))}
        </ul>
      )}
      {pv.counts.beyond_horizon > 0 ? (
        <p className="mt-2 text-[10px] text-slate-400">
          {faNum(pv.counts.beyond_horizon)} مورد بیرون از افق زمانی بودند و زمان‌بندی نشدند (صبر می‌کنند تا اسلات مناسب‌تر).
        </p>
      ) : null}
    </SectionCard>
  );
}

// ------------------------------------------------------------------- marketing line health
const BLOCKER_TONE: Record<string, "slate" | "amber" | "sky" | "green" | "red" | "violet" | "orange" | "rose"> = {
  critical: "red", high: "orange", medium: "amber", low: "sky",
};
const SCORE_TONE = (score: number) => (score >= 80 ? "green" : score >= 55 ? "amber" : score >= 30 ? "orange" : "red");

function HealthPanel({ onDone }: { onDone?: () => void }) {
  const { toast } = useToast();
  const { isSalesManager, isAdmin } = useAuth();
  const canWrite = isSalesManager || isAdmin;
  const health = useApi(() => api.marketing.lineHealth(), []);
  const [busy, setBusy] = useState(false);

  async function nudge() {
    setBusy(true);
    try {
      const r = await api.marketing.nudgeHealth({ min_severity: "medium" });
      toast(r.notified ? `${faNum(r.notified)} یادآوری برای ${faNum(r.blockers.length)} گره ارسال شد` : "گره قابل‌یادآوری‌ای نبود", "success");
      health.reload();
      onDone?.();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ارسال یادآوری ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  async function escalate() {
    setBusy(true);
    try {
      const r = await api.marketing.escalateReview({});
      const bits = [r.reminded ? `${faNum(r.reminded)} یادآوری` : "", r.escalated ? `${faNum(r.escalated)} تشدید به مدیر` : ""].filter(Boolean);
      toast(bits.length ? `کیف تأیید: قدیمی‌ترین ${faNum(r.oldest_days)} روز — ${bits.join(" و ")}` : "موردی برای تشدید نبود (هیچ محتوای پیر در صف نیست)", "success");
      health.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "تشدید ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  if (health.loading) return <CardSkeleton count={1} />;
  if (health.error) return <ErrorState message={health.error} onRetry={health.reload} />;
  const h: HealthSummary = health.data ?? { healthy: true, score: 100, level: "سالم", blocker_count: 0, blockers: [], counts: { awaiting_approval: 0, scheduled: 0, published: 0, active_campaigns: 0, new_ideas: 0 }, generated_at: "" };

  return (
    <SectionCard
      title="سلامت خط بازاریابی"
      description="گره‌ها فقط از رکوردهای واقعی تشخیص داده می‌شوند؛ یادآوری از انسان می‌خواهد درگاه را باز کند و هرگز خودش تأیید یا انتشار انجام نمی‌دهد."
      actions={
        <span className="flex items-center gap-2">
          <Badge tone={SCORE_TONE(h.score)}>امتیاز {faNum(h.score)} — {h.level}</Badge>
          {canWrite && h.counts.awaiting_approval > 0 ? (
            <button type="button" className="btn-secondary btn-sm" onClick={escalate} disabled={busy}>
              <Send size={13} aria-hidden /> تشدید صف تأیید
            </button>
          ) : null}
          {canWrite && h.blockers.length > 0 ? (
            <button type="button" className="btn-primary btn-sm" onClick={nudge} disabled={busy}>
              <Send size={13} aria-hidden /> {busy ? "در حال ارسال…" : "یادآوری گره‌ها"}
            </button>
          ) : null}
        </span>
      }
    >
      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
        <Stat label="در انتظار تأیید" value={h.counts.awaiting_approval} />
        <Stat label="زمان‌بندی‌شده" value={h.counts.scheduled} />
        <Stat label="منتشرشده" value={h.counts.published} />
        <Stat label="کمپین فعال" value={h.counts.active_campaigns} />
        <Stat label="ایدهٔ جدید" value={h.counts.new_ideas} />
      </div>
      {h.healthy ? (
        <p className="flex items-center gap-1 text-[11px] text-emerald-600 dark:text-emerald-400">
          <Activity size={13} aria-hidden /> خط بازاریابی بدون گره فعال است.
        </p>
      ) : (
        <ul className="space-y-2">
          {h.blockers.map((b: HealthBlocker) => (
            <li key={b.code} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-slate-700 dark:text-slate-200">{b.title}</span>
                <Badge tone={BLOCKER_TONE[b.severity] ?? "slate"}>{b.severity_fa} · {faNum(b.count)}</Badge>
              </div>
              <p className="mt-1 text-slate-600 dark:text-slate-300">{b.detail}</p>
              <p className="mt-1 text-[10px] text-slate-400">اقدام: {b.action}</p>
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}

// ------------------------------------------------------------------- content/channel performance
function ScoreTable({ rows, empty }: { rows: ScoreRow[]; empty: string }) {
  if (!rows.length) return <p className="text-[11px] text-slate-400">{empty}</p>;
  return (
    <ul className="space-y-1.5">
      {rows.map((r, i) => (
        <li key={`${r.piece_id}-${i}`} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate font-bold text-slate-700 dark:text-slate-200">{r.title || `محتوای #${faNum(r.piece_id)}`}</span>
            <span className="flex shrink-0 items-center gap-1.5">
              <Badge tone="slate">{CHANNEL_LABEL[r.channel_key] ?? r.channel_key}</Badge>
              <Badge tone={SCORE_TONE(Math.max(0, Math.min(100, Math.round(r.score / 10))))}>{faNum(r.score)}</Badge>
            </span>
          </div>
          <div className="num mt-1 flex flex-wrap gap-2 text-[10px] text-slate-400">
            <span>نمایش {faNum(r.impressions)}</span>
            <span>کلیک {faNum(r.clicks)}</span>
            <span>تعامل {faNum(r.engagements)}</span>
            <span>سرنخ {faNum(r.leads)}</span>
            <span>نرخ کلیک {faNum(r.ctr_pct)}٪</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

function PerformancePanel({ campaignId }: { campaignId: number | null }) {
  const perf = useApi(() => api.marketing.performanceInsights(campaignId ?? undefined), [campaignId]);
  if (perf.loading) return <CardSkeleton count={1} />;
  if (perf.error) return <ErrorState message={perf.error} onRetry={perf.reload} />;
  const data: PerformanceInsights = perf.data ?? { has_data: false, scored_pieces: 0, unmeasured_published: 0, winners: [], losers: [], channels: [], recommendations: [], generated_at: "" };

  return (
    <SectionCard
      title="امتیاز عملکرد محتوا و کانال"
      description="رتبه‌بندی فقط از متریک‌های واقعیِ ثبت‌شده (نمایش/کلیک/تعامل/سرنخ) ساخته می‌شود؛ محتوای بدون متریک در جدول نمی‌آید و عددی از خود ساخته نمی‌شود."
    >
      {!data.has_data ? (
        <p className="text-[11px] text-slate-500">هنوز متریک واقعی‌ای برای رتبه‌بندی وارد نشده است. از «واردات متریک (CSV)» داده‌ها را ثبت کنید.</p>
      ) : (
        <>
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Stat label="محتوای امتیازگرفته" value={data.scored_pieces} />
            <Stat label="منتشرشدهٔ بدون متریک" value={data.unmeasured_published} />
            <Stat label="کانال‌های سنجیده‌شده" value={data.channels.length} />
          </div>
          <div className="mb-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">
                <Activity size={13} className="ml-1 inline" aria-hidden /> بهترین‌ها
              </h4>
              <ScoreTable rows={data.winners} empty="محتوایی با امتیاز مثبت ثبت نشده." />
            </div>
            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">
                <BarChart3 size={13} className="ml-1 inline" aria-hidden /> ضعیف‌ترین‌ها
              </h4>
              <ScoreTable rows={data.losers} empty="محتوای ضعیفی مشخص نشده است." />
            </div>
          </div>
          {data.channels.length > 0 && (
            <div className="mb-4">
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">بازده کانال‌ها</h4>
              <ul className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
                {data.channels.map((c: ChannelRoiRow, i) => (
                  <li key={`${c.channel_key}-${i}`} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-700 dark:text-slate-200">{CHANNEL_LABEL[c.channel_key] ?? c.channel_key}</span>
                      <Badge tone={i === 0 ? "green" : "slate"}>{faNum(c.score)}</Badge>
                    </div>
                    <div className="num mt-1 flex flex-wrap gap-2 text-[10px] text-slate-400">
                      <span>سرنخ {faNum(c.leads)}</span>
                      <span>تعامل {faNum(c.engagements)}</span>
                      <span>نرخ کلیک {faNum(c.ctr_pct)}٪</span>
                      <span>سنجیده {faNum(c.pieces_measured)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.recommendations.length > 0 && (
            <div>
              <h4 className="mb-2 text-xs font-bold text-slate-600 dark:text-slate-300">توصیه‌ها</h4>
              <ul className="space-y-1.5">
                {data.recommendations.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-[11px]">
                    <Badge tone={REC_TONE[r.level] ?? "slate"}>{r.level}</Badge>
                    <span className="text-slate-600 dark:text-slate-300">{r.text}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </SectionCard>
  );
}

// ------------------------------------------------------------------- UTM-tracked links
function LinksPanel({ campaigns }: { campaigns: Array<{ id: number; name: string }> }) {
  const { toast } = useToast();
  const [cid, setCid] = useState<number | null>(campaigns[0]?.id ?? null);
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<CampaignLinks | null>(null);

  async function generate() {
    if (!cid) { toast("ابتدا یک کمپین انتخاب کنید", "error"); return; }
    setBusy(true);
    try {
      const r = await api.marketing.campaignLinks(cid, target.trim());
      setResult(r);
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ساخت لینک ناموفق بود", "error");
    } finally { setBusy(false); }
  }

  async function copy(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      toast("لینک کپی شد", "success");
    } catch {
      toast("کپی در این مرورگر ممکن نیست؛ لینک را دستی بردارید", "error");
    }
  }

  return (
    <SectionCard
      title="لینک ردیابی (UTM)"
      description="UTM فقط از نام کمپین، زاویه و شناسهٔ واقعی محتوا ساخته می‌شود و هیچ‌جا ذخیره یا منتشر نمی‌شود؛ برای چسباندن در بیویو/پست دستی استفاده کنید."
    >
      <div className="mb-3 grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <Field label="کمپین">
          <select value={cid ?? ""} onChange={(e) => { setCid(e.target.value ? Number(e.target.value) : null); setResult(null); }}
            className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950">
            {!campaigns.length && <option value="">کمپینی نیست</option>}
            {campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        <Field label="مسیر مقصد (اختیاری)">
          <Input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="/services/crm" />
        </Field>
        <button type="button" className="btn-primary btn-sm" onClick={generate} disabled={busy || !cid}>
          <Wand2 size={13} aria-hidden /> {busy ? "در حال ساخت…" : "ساخت لینک‌ها"}
        </button>
      </div>
      {result && (
        result.links.length ? (
          <div className="space-y-1.5">
            <p className="num text-[10px] text-slate-400">پایه: {result.base} · کمپین: {result.campaign_name}</p>
            <ul className="space-y-1.5">
              {result.links.map((l, i) => (
                <li key={`${l.piece_id}-${i}`} className="rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-bold text-slate-700 dark:text-slate-200">{l.title || `محتوای #${faNum(l.piece_id)}`}</span>
                    <Badge tone="slate">{CHANNEL_LABEL[l.channel_key] ?? l.channel_key}</Badge>
                  </div>
                  <div className="mt-1 flex items-center gap-2">
                    <code dir="ltr" className="num min-w-0 flex-1 truncate rounded bg-slate-50 px-2 py-1 text-[10px] text-slate-500 dark:bg-slate-900">{l.url}</code>
                    <button type="button" className="btn-ghost btn-sm shrink-0" onClick={() => copy(l.url)} aria-label="کپی لینک">
                      <Send size={12} aria-hidden /> کپی
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : <p className="text-[11px] text-slate-500">برای این کمپین محتوایی در وضعیت تأیید/زمان‌بندی/منتشرشده نبود.</p>
      )}
    </SectionCard>
  );
}
