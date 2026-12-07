"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BadgeCheck,
  Bot,
  Briefcase,
  Cpu,
  HeartPulse,
  KeyRound,
  Pencil,
  Plus,
  Save,
  ShieldAlert,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CodingAgentsTab } from "@/components/CodingAgentsTab";
import { Tabs, type TabItem } from "@/components/Tabs";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { DataTable, type Column } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton, LoadingBlock, TableSkeleton } from "@/components/Loading";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { Field, Input, Select, Textarea, Toggle } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import {
  api,
  type AcceptanceRecord,
  type AuditLogOut,
  type ModelOut,
  type PolicyOut,
  type PortfolioOut,
  type ProviderOut,
  type ServiceOut,
  type UsageSummary,
} from "@/lib/api";
import { faNum, formatDateTime } from "@/lib/format";
import {
  ACCEPTANCE_STATUS_LABELS,
  ACCEPTANCE_STATUS_TONES,
  AI_ENGINE_LABELS,
  APPROVAL_MODE_LABELS,
  BUILDER_ENGINE_LABELS,
  CAPABILITY_LABELS,
  HEALTH_LABELS,
  HEALTH_TONES,
  PROVIDER_KIND_LABELS,
  SCORING_WEIGHT_LABELS,
  SERVICE_CATEGORY_LABELS,
  TASK_LABELS,
} from "@/lib/labels";

const TABS: TabItem[] = [
  { key: "profile", label: "پروفایل شرکت" },
  { key: "services", label: "خدمات" },
  { key: "portfolio", label: "نمونه‌کارها" },
  { key: "ai", label: "ارائه‌دهندگان و مدل‌های AI" },
  { key: "coding-agents", label: "ایجنت‌های کدنویسی" },
  { key: "policies", label: "سیاست‌های خودکارسازی" },
  { key: "settings", label: "تنظیمات" },
  { key: "audit", label: "لاگ ممیزی" },
  { key: "acceptance", label: "پذیرش منابع" },
];

export default function AdminPage() {
  return (
    <AppShell title="مدیریت سیستم">
      <AdminContent />
    </AppShell>
  );
}

function AdminContent() {
  const { isAdmin, loading } = useAuth();
  const [tab, setTab] = useState("profile");

  if (loading) return <LoadingBlock label="در حال بررسی دسترسی…" />;

  if (!isAdmin) {
    return (
      <EmptyState
        icon={<ShieldAlert size={36} strokeWidth={1.5} aria-hidden />}
        title="دسترسی ندارید"
        description="این بخش فقط برای مدیر سیستم در دسترس است."
      />
    );
  }

  return (
    <div className="space-y-5">
      <Tabs tabs={TABS} active={tab} onChange={setTab} />
      {tab === "profile" && <ProfileTab />}
      {tab === "services" && <ServicesTab />}
      {tab === "portfolio" && <PortfolioTab />}
      {tab === "ai" && <AiTab />}
      {tab === "coding-agents" && <CodingAgentsTab />}
      {tab === "policies" && <PoliciesTab />}
      {tab === "settings" && <SettingsTab />}
      {tab === "audit" && <AuditTab />}
      {tab === "acceptance" && <AcceptanceTab />}
    </div>
  );
}

// ==========================================================================
//  Helpers
// ==========================================================================

function parseJsonField<T>(text: string, fallback: T): { ok: true; value: T } | { ok: false; error: string } {
  const trimmed = text.trim();
  if (!trimmed) return { ok: true, value: fallback };
  try {
    return { ok: true, value: JSON.parse(trimmed) as T };
  } catch {
    return { ok: false, error: "JSON نامعتبر است" };
  }
}

function linesToList(text: string): string[] {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
}

function commaToList(text: string): string[] {
  return text
    .split(",")
    .map((l) => l.trim())
    .filter(Boolean);
}

function commaNums(text: string): number[] {
  return commaToList(text)
    .map((x) => Number(x.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))))
    .filter((n) => Number.isFinite(n));
}

function jsonStr(value: unknown): string {
  try {
    return JSON.stringify(value ?? null, null, 2);
  } catch {
    return "";
  }
}

function errMsg(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

// ==========================================================================
//  Tab: Company profile
// ==========================================================================

function ProfileTab() {
  const toast = useToast();
  const profile = useApi(() => api.admin.companyProfile(), []);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    legal_name: "",
    brand_name: "",
    brand_name_fa: "",
    description: "",
    communication_identity: "",
    approved_statements: "",
    contact_info: "",
    pricing_policy: "",
    team_info: "",
  });
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const p = profile.data;
    if (p && !loaded) {
      setForm({
        legal_name: p.legal_name ?? "",
        brand_name: p.brand_name ?? "",
        brand_name_fa: p.brand_name_fa ?? "",
        description: p.description ?? "",
        communication_identity: p.communication_identity ?? "",
        approved_statements: (p.approved_statements ?? []).join("\n"),
        contact_info: jsonStr(p.contact_info ?? {}),
        pricing_policy: jsonStr(p.pricing_policy ?? {}),
        team_info: jsonStr(p.team_info ?? []),
      });
      setLoaded(true);
    }
  }, [profile.data, loaded]);

  const save = async () => {
    const contact = parseJsonField<Record<string, unknown>>(form.contact_info, {});
    if (!contact.ok) return void toast.error(`اطلاعات تماس: ${contact.error}`);
    const pricing = parseJsonField<Record<string, unknown>>(form.pricing_policy, {});
    if (!pricing.ok) return void toast.error(`سیاست قیمت‌گذاری: ${pricing.error}`);
    const team = parseJsonField<unknown[]>(form.team_info, []);
    if (!team.ok) return void toast.error(`اطلاعات تیم: ${team.error}`);

    setSaving(true);
    try {
      await api.admin.updateCompanyProfile({
        legal_name: form.legal_name,
        brand_name: form.brand_name,
        brand_name_fa: form.brand_name_fa,
        description: form.description,
        communication_identity: form.communication_identity,
        approved_statements: linesToList(form.approved_statements),
        contact_info: contact.value,
        pricing_policy: pricing.value,
        team_info: team.value,
      });
      toast.success("پروفایل شرکت ذخیره شد");
      profile.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره پروفایل شرکت"));
    } finally {
      setSaving(false);
    }
  };

  if (profile.loading) return <CardSkeleton count={3} />;
  if (profile.error) return <ErrorState message={profile.error} onRetry={profile.reload} />;

  return (
    <SectionCard
      title="پروفایل شرکت"
      description="هویت شرکت که AI در تحلیل‌ها، پیشنهادها و مکالمات از آن استفاده می‌کند."
      actions={
        <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={saving}>
          <Save size={14} aria-hidden className="ml-1" />
          {saving ? "در حال ذخیره…" : "ذخیره تغییرات"}
        </button>
      }
    >
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="نام حقوقی">
          <Input value={form.legal_name} onChange={(e) => setForm({ ...form, legal_name: e.target.value })} />
        </Field>
        <Field label="نام تجاری (انگلیسی)">
          <Input value={form.brand_name} onChange={(e) => setForm({ ...form, brand_name: e.target.value })} />
        </Field>
        <Field label="نام تجاری (فارسی)">
          <Input value={form.brand_name_fa} onChange={(e) => setForm({ ...form, brand_name_fa: e.target.value })} />
        </Field>
        <Field label="هویت ارتباطی" hint="لحن و سبک ارتباطی AI در مکالمات و پیشنهادها.">
          <Input
            value={form.communication_identity}
            onChange={(e) => setForm({ ...form, communication_identity: e.target.value })}
          />
        </Field>
        <div className="md:col-span-2">
          <Field label="معرفی شرکت">
            <Textarea
              rows={4}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </Field>
        </div>
        <div className="md:col-span-2">
          <Field
            label="جملات تأییدشده (هر خط یک مورد)"
            hint="فقط این جملات می‌توانند عیناً در متون پیشنهاد ذکر شوند؛ از بزرگ‌نمایی جلوگیری می‌کند."
          >
            <Textarea
              rows={4}
              value={form.approved_statements}
              onChange={(e) => setForm({ ...form, approved_statements: e.target.value })}
            />
          </Field>
        </div>
        <Field label="اطلاعات تماس (JSON)">
          <Textarea
            rows={5}
            dir="ltr"
            className="num text-xs"
            value={form.contact_info}
            onChange={(e) => setForm({ ...form, contact_info: e.target.value })}
          />
        </Field>
        <Field label="سیاست قیمت‌گذاری (JSON)">
          <Textarea
            rows={5}
            dir="ltr"
            className="num text-xs"
            value={form.pricing_policy}
            onChange={(e) => setForm({ ...form, pricing_policy: e.target.value })}
          />
        </Field>
        <div className="md:col-span-2">
          <Field label="اطلاعات تیم (JSON آرایه‌ای)">
            <Textarea
              rows={4}
              dir="ltr"
              className="num text-xs"
              value={form.team_info}
              onChange={(e) => setForm({ ...form, team_info: e.target.value })}
            />
          </Field>
        </div>
      </div>
    </SectionCard>
  );
}

// ==========================================================================
//  Tab: Services
// ==========================================================================

const CATEGORY_OPTIONS = Object.entries(SERVICE_CATEGORY_LABELS).map(([value, label]) => ({ value, label }));

interface ServiceForm {
  category: string;
  name_fa: string;
  name_en: string;
  description: string;
  related_services: string;
  is_active: boolean;
}

const emptyService: ServiceForm = {
  category: "software",
  name_fa: "",
  name_en: "",
  description: "",
  related_services: "",
  is_active: true,
};

function ServicesTab() {
  const toast = useToast();
  const services = useApi(() => api.admin.services(), []);
  const [modal, setModal] = useState<{ open: boolean; edit: ServiceOut | null }>({ open: false, edit: null });
  const [form, setForm] = useState<ServiceForm>(emptyService);
  const [saving, setSaving] = useState(false);
  const [del, setDel] = useState<ServiceOut | null>(null);
  const [deleting, setDeleting] = useState(false);

  const openCreate = () => {
    setForm(emptyService);
    setModal({ open: true, edit: null });
  };
  const openEdit = (s: ServiceOut) => {
    setForm({
      category: s.category || "software",
      name_fa: s.name_fa ?? "",
      name_en: s.name_en ?? "",
      description: s.description ?? "",
      related_services: (s.related_services ?? []).join("، "),
      is_active: s.is_active,
    });
    setModal({ open: true, edit: s });
  };

  const save = async () => {
    if (!form.name_fa.trim()) return void toast.error("نام فارسی خدمت الزامی است");
    const body = {
      category: form.category,
      name_fa: form.name_fa.trim(),
      name_en: form.name_en.trim(),
      description: form.description.trim(),
      related_services: form.related_services
        .split(/[,،]/)
        .map((x) => x.trim())
        .filter(Boolean),
      is_active: form.is_active,
    };
    setSaving(true);
    try {
      if (modal.edit) await api.admin.updateService(modal.edit.id, body);
      else await api.admin.createService(body);
      toast.success(modal.edit ? "خدمت به‌روزرسانی شد" : "خدمت جدید ایجاد شد");
      setModal({ open: false, edit: null });
      services.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره خدمت"));
    } finally {
      setSaving(false);
    }
  };

  const doDelete = async () => {
    if (!del) return;
    setDeleting(true);
    try {
      await api.admin.deleteService(del.id);
      toast.success("خدمت حذف شد");
      setDel(null);
      services.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در حذف خدمت"));
    } finally {
      setDeleting(false);
    }
  };

  const columns: Column<ServiceOut>[] = [
    { key: "id", header: "شناسه", render: (s) => <span className="num">#{faNum(s.id)}</span> },
    {
      key: "category",
      header: "دسته",
      render: (s) => <Badge tone="indigo">{SERVICE_CATEGORY_LABELS[s.category] ?? s.category}</Badge>,
    },
    { key: "name_fa", header: "نام فارسی", render: (s) => <span className="font-medium">{s.name_fa}</span> },
    {
      key: "name_en",
      header: "نام انگلیسی",
      render: (s) => <span dir="ltr" className="text-xs text-slate-500 dark:text-slate-400">{s.name_en || "—"}</span>,
    },
    {
      key: "related",
      header: "خدمات مرتبط",
      render: (s) =>
        (s.related_services?.length ?? 0) > 0 ? (
          <div className="flex flex-wrap gap-1">
            {(s.related_services ?? []).map((r) => (
              <Badge key={r} tone="slate">{r}</Badge>
            ))}
          </div>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: "is_active",
      header: "وضعیت",
      render: (s) => <StatusPill label={s.is_active ? "فعال" : "غیرفعال"} tone={s.is_active ? "green" : "slate"} />,
    },
    {
      key: "actions",
      header: "عملیات",
      render: (s) => (
        <div className="flex items-center gap-1">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEdit(s)} aria-label={`ویرایش ${s.name_fa}`}>
            <Pencil size={13} aria-hidden />
          </button>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={() => setDel(s)}
            aria-label={`حذف ${s.name_fa}`}
          >
            <Trash2 size={13} aria-hidden />
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <SectionCard
        title="خدمات شرکت"
        description="فهرست خدماتی که AI برای تطابق با نیاز مشتریان و تولید پیشنهاد استفاده می‌کند."
        padded={false}
        actions={
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
            <Plus size={14} aria-hidden className="ml-1" />
            خدمت جدید
          </button>
        }
      >
        {services.loading ? (
          <TableSkeleton rows={5} cols={5} />
        ) : services.error ? (
          <div className="p-5">
            <ErrorState message={services.error} onRetry={services.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={services.data ?? []}
            keyOf={(s) => s.id}
            emptyTitle="خدمتی ثبت نشده است"
            emptyDescription="برای اینکه AI بتواند پیشنهاد دقیق تولید کند، خدمات شرکت را ثبت کنید."
          />
        )}
      </SectionCard>

      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false, edit: null })}
        title={modal.edit ? `ویرایش خدمت: ${modal.edit.name_fa}` : "خدمت جدید"}
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setModal({ open: false, edit: null })}>
              انصراف
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={saving}>
              {saving ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <div className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="دسته" required>
              <Select options={CATEGORY_OPTIONS} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            </Field>
            <Field label="نام فارسی" required>
              <Input value={form.name_fa} onChange={(e) => setForm({ ...form, name_fa: e.target.value })} />
            </Field>
          </div>
          <Field label="نام انگلیسی">
            <Input value={form.name_en} onChange={(e) => setForm({ ...form, name_en: e.target.value })} dir="ltr" />
          </Field>
          <Field label="شرح خدمت">
            <Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <Field label="خدمات مرتبط" hint="با کاما جدا کنید.">
            <Input value={form.related_services} onChange={(e) => setForm({ ...form, related_services: e.target.value })} />
          </Field>
          <Toggle checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="فعال باشد" />
        </div>
      </Modal>

      <ConfirmDialog
        open={del !== null}
        onClose={() => setDel(null)}
        onConfirm={() => void doDelete()}
        busy={deleting}
        danger
        title="حذف خدمت"
        message={`آیا از حذف خدمت «${del?.name_fa ?? ""}» مطمئن هستید؟ این عملیات بازگشت‌پذیر نیست.`}
        confirmLabel="حذف کن"
      />
    </>
  );
}

// ==========================================================================
//  Tab: Portfolio
// ==========================================================================

interface PortfolioForm {
  title: string;
  description: string;
  url: string;
  verified: boolean;
}

const emptyPortfolio: PortfolioForm = { title: "", description: "", url: "", verified: false };

function PortfolioTab() {
  const toast = useToast();
  const items = useApi(() => api.admin.portfolio(), []);
  const [modal, setModal] = useState<{ open: boolean; edit: PortfolioOut | null }>({ open: false, edit: null });
  const [form, setForm] = useState<PortfolioForm>(emptyPortfolio);
  const [saving, setSaving] = useState(false);
  const [del, setDel] = useState<PortfolioOut | null>(null);
  const [deleting, setDeleting] = useState(false);

  const openCreate = () => {
    setForm(emptyPortfolio);
    setModal({ open: true, edit: null });
  };
  const openEdit = (p: PortfolioOut) => {
    setForm({ title: p.title ?? "", description: p.description ?? "", url: p.url ?? "", verified: p.verified });
    setModal({ open: true, edit: p });
  };

  const save = async () => {
    if (!form.title.trim()) return void toast.error("عنوان نمونه‌کار الزامی است");
    const body = { title: form.title.trim(), description: form.description.trim(), url: form.url.trim(), verified: form.verified };
    setSaving(true);
    try {
      if (modal.edit) await api.admin.updatePortfolio(modal.edit.id, body);
      else await api.admin.createPortfolio(body);
      toast.success(modal.edit ? "نمونه‌کار به‌روزرسانی شد" : "نمونه‌کار جدید ایجاد شد");
      setModal({ open: false, edit: null });
      items.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره نمونه‌کار"));
    } finally {
      setSaving(false);
    }
  };

  const doDelete = async () => {
    if (!del) return;
    setDeleting(true);
    try {
      await api.admin.deletePortfolio(del.id);
      toast.success("نمونه‌کار حذف شد");
      setDel(null);
      items.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در حذف نمونه‌کار"));
    } finally {
      setDeleting(false);
    }
  };

  const columns: Column<PortfolioOut>[] = [
    { key: "id", header: "شناسه", render: (p) => <span className="num">#{faNum(p.id)}</span> },
    { key: "title", header: "عنوان", render: (p) => <span className="font-medium">{p.title}</span> },
    {
      key: "url",
      header: "پیوند",
      render: (p) =>
        p.url ? (
          <a href={p.url} target="_blank" rel="noopener noreferrer" className="link text-xs" dir="ltr">
            {p.url}
          </a>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: "verified",
      header: "تأییدشده",
      render: (p) =>
        p.verified ? (
          <Badge tone="green">
            <BadgeCheck size={12} aria-hidden />
            تأییدشده
          </Badge>
        ) : (
          <Badge tone="amber">
            <AlertTriangle size={12} aria-hidden />
            تأییدنشده
          </Badge>
        ),
    },
    {
      key: "actions",
      header: "عملیات",
      render: (p) => (
        <div className="flex items-center gap-1">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEdit(p)} aria-label={`ویرایش ${p.title}`}>
            <Pencil size={13} aria-hidden />
          </button>
          <button type="button" className="btn btn-danger btn-sm" onClick={() => setDel(p)} aria-label={`حذف ${p.title}`}>
            <Trash2 size={13} aria-hidden />
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <SectionCard
        title="نمونه‌کارها"
        description="پروژه‌هایی که AI می‌تواند در پیشنهادها به آن‌ها استناد کند."
        padded={false}
        actions={
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
            <Plus size={14} aria-hidden className="ml-1" />
            نمونه‌کار جدید
          </button>
        }
      >
        <div className="flex items-start gap-2 border-b border-amber-200 bg-amber-50 px-5 py-3 text-xs leading-6 text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-300">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
          <p>
            <strong>هشدار صداقت:</strong> AI فقط مجاز است نمونه‌کارهای «تأییدشده» را در پیشنهادها ذکر کند.
            پیش از علامت‌گذاری به‌عنوان تأییدشده، از واقعی و قابل استناد بودن پروژه اطمینان حاصل کنید.
          </p>
        </div>
        {items.loading ? (
          <TableSkeleton rows={5} cols={4} />
        ) : items.error ? (
          <div className="p-5">
            <ErrorState message={items.error} onRetry={items.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={items.data ?? []}
            keyOf={(p) => p.id}
            emptyTitle="نمونه‌کاری ثبت نشده است"
            emptyDescription="بدون نمونه‌کار تأییدشده، AI نمی‌تواند سابقه اجرایی شرکت را مستند کند."
          />
        )}
      </SectionCard>

      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false, edit: null })}
        title={modal.edit ? `ویرایش نمونه‌کار: ${modal.edit.title}` : "نمونه‌کار جدید"}
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setModal({ open: false, edit: null })}>
              انصراف
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={saving}>
              {saving ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <div className="grid gap-4">
          <Field label="عنوان" required>
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <Field label="شرح پروژه">
            <Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <Field label="پیوند (URL)">
            <Input value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} dir="ltr" />
          </Field>
          <Toggle checked={form.verified} onChange={(v) => setForm({ ...form, verified: v })} label="تأییدشده (قابل استناد توسط AI)" />
          {form.verified && (
            <p className="text-[11px] leading-5 text-amber-600 dark:text-amber-400">
              با فعال‌کردن این گزینه، این نمونه‌کار در متن پیشنهادها به مشتریان ذکر خواهد شد؛ فقط در صورت اطمینان کامل آن را فعال کنید.
            </p>
          )}
        </div>
      </Modal>

      <ConfirmDialog
        open={del !== null}
        onClose={() => setDel(null)}
        onConfirm={() => void doDelete()}
        busy={deleting}
        danger
        title="حذف نمونه‌کار"
        message={`آیا از حذف نمونه‌کار «${del?.title ?? ""}» مطمئن هستید؟`}
        confirmLabel="حذف کن"
      />
    </>
  );
}

// ==========================================================================
//  Tab: AI providers + models
// ==========================================================================

interface ProviderForm {
  name: string;
  kind: string;
  base_url: string;
  api_key: string;
  is_enabled: boolean;
}

const emptyProvider: ProviderForm = { name: "", kind: "openai_compatible", base_url: "", api_key: "", is_enabled: false };

const KIND_OPTIONS = Object.entries(PROVIDER_KIND_LABELS).map(([value, label]) => ({ value, label }));
const TASK_OPTIONS = Object.entries(TASK_LABELS).map(([value, label]) => ({ value, label }));

function AiTab() {
  const toast = useToast();
  const providers = useApi(() => api.admin.providers(), []);
  const models = useApi(() => api.admin.models(), []);
  const [usageDays, setUsageDays] = useState("30");
  const usage = useApi(() => api.admin.usage(Number(usageDays) || 30), [usageDays]);
  const [checking, setChecking] = useState(false);
  const [healthResults, setHealthResults] = useState<Array<Record<string, unknown>> | null>(null);

  const [pModal, setPModal] = useState<{ open: boolean; edit: ProviderOut | null }>({ open: false, edit: null });
  const [pForm, setPForm] = useState<ProviderForm>(emptyProvider);
  const [pSaving, setPSaving] = useState(false);
  const [pDel, setPDel] = useState<ProviderOut | null>(null);

  const [mModal, setMModal] = useState<{ open: boolean; edit: ModelOut | null }>({ open: false, edit: null });
  const [mForm, setMForm] = useState({
    provider_id: "",
    model_name: "",
    task: "analyze",
    priority: "1",
    is_fallback: false,
    max_tokens: "2048",
    temperature: "0.3",
    cost_in: "0",
    cost_out: "0",
    is_enabled: true,
  });
  const [mSaving, setMSaving] = useState(false);
  const [mDel, setMDel] = useState<ModelOut | null>(null);

  const openProviderCreate = () => {
    setPForm(emptyProvider);
    setPModal({ open: true, edit: null });
  };
  const openProviderEdit = (p: ProviderOut) => {
    setPForm({ name: p.name ?? "", kind: p.kind || "openai_compatible", base_url: p.base_url ?? "", api_key: "", is_enabled: p.is_enabled });
    setPModal({ open: true, edit: p });
  };

  const saveProvider = async () => {
    if (!pForm.name.trim()) return void toast.error("نام ارائه‌دهنده الزامی است");
    const body: Record<string, unknown> = {
      name: pForm.name.trim(),
      kind: pForm.kind,
      base_url: pForm.base_url.trim(),
      is_enabled: pForm.is_enabled,
    };
    // کلید API فقط نوشتنی است؛ در صورت خالی‌بودن در ویرایش، ارسال نمی‌شود تا کلید قبلی حفظ گردد
    if (pForm.api_key) body.api_key = pForm.api_key;
    setPSaving(true);
    try {
      if (pModal.edit) await api.admin.updateProvider(pModal.edit.id, body);
      else await api.admin.createProvider(body);
      toast.success(pModal.edit ? "ارائه‌دهنده به‌روزرسانی شد" : "ارائه‌دهنده جدید ایجاد شد");
      setPModal({ open: false, edit: null });
      providers.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره ارائه‌دهنده"));
    } finally {
      setPSaving(false);
    }
  };

  const runHealthCheck = async () => {
    setChecking(true);
    try {
      const res = await api.admin.healthCheck();
      setHealthResults(res.results ?? []);
      toast.success("بررسی سلامت انجام شد");
      providers.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در بررسی سلامت"));
    } finally {
      setChecking(false);
    }
  };

  const openModelCreate = () => {
    setMForm({
      provider_id: providers.data?.[0] ? String(providers.data[0].id) : "",
      model_name: "",
      task: "analyze",
      priority: "1",
      is_fallback: false,
      max_tokens: "2048",
      temperature: "0.3",
      cost_in: "0",
      cost_out: "0",
      is_enabled: true,
    });
    setMModal({ open: true, edit: null });
  };
  const openModelEdit = (m: ModelOut) => {
    setMForm({
      provider_id: String(m.provider_id),
      model_name: m.model_name ?? "",
      task: m.task || "analyze",
      priority: String(m.priority ?? 1),
      is_fallback: m.is_fallback,
      max_tokens: String(m.max_tokens ?? 2048),
      temperature: String(m.temperature ?? 0.3),
      cost_in: String(m.cost_per_1k_input ?? 0),
      cost_out: String(m.cost_per_1k_output ?? 0),
      is_enabled: m.is_enabled,
    });
    setMModal({ open: true, edit: m });
  };

  const saveModel = async () => {
    const providerId = Number(mForm.provider_id);
    if (!providerId) return void toast.error("ارائه‌دهنده را انتخاب کنید");
    if (!mForm.model_name.trim()) return void toast.error("نام مدل الزامی است");
    const body = {
      provider_id: providerId,
      model_name: mForm.model_name.trim(),
      task: mForm.task,
      priority: Number(mForm.priority) || 1,
      is_fallback: mForm.is_fallback,
      max_tokens: Number(mForm.max_tokens) || 2048,
      temperature: Number(mForm.temperature) || 0,
      cost_per_1k_input: Number(mForm.cost_in) || 0,
      cost_per_1k_output: Number(mForm.cost_out) || 0,
      is_enabled: mForm.is_enabled,
    };
    setMSaving(true);
    try {
      if (mModal.edit) await api.admin.updateModel(mModal.edit.id, body);
      else await api.admin.createModel(body);
      toast.success(mModal.edit ? "مدل به‌روزرسانی شد" : "مدل جدید ایجاد شد");
      setMModal({ open: false, edit: null });
      models.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره مدل"));
    } finally {
      setMSaving(false);
    }
  };

  const providerColumns: Column<ProviderOut>[] = [
    { key: "name", header: "نام", render: (p) => <span className="font-medium">{p.name}</span> },
    { key: "kind", header: "نوع", render: (p) => PROVIDER_KIND_LABELS[p.kind] ?? p.kind },
    {
      key: "base_url",
      header: "آدرس پایه",
      render: (p) => <span dir="ltr" className="text-xs text-slate-500 dark:text-slate-400">{p.base_url || "—"}</span>,
    },
    {
      key: "has_key",
      header: "کلید API",
      render: (p) =>
        p.has_key ? (
          <Badge tone="green">
            <KeyRound size={12} aria-hidden />
            ثبت‌شده (رمزنگاری‌شده)
          </Badge>
        ) : (
          <Badge tone="red">
            <KeyRound size={12} aria-hidden />
            ثبت نشده
          </Badge>
        ),
    },
    {
      key: "health",
      header: "سلامت",
      render: (p) => (
        <StatusPill label={HEALTH_LABELS[p.health_status] ?? p.health_status ?? "نامشخص"} tone={HEALTH_TONES[p.health_status] ?? "slate"} />
      ),
    },
    {
      key: "last_checked_at",
      header: "آخرین بررسی",
      render: (p) => <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(p.last_checked_at)}</span>,
    },
    {
      key: "is_enabled",
      header: "وضعیت",
      render: (p) => <StatusPill label={p.is_enabled ? "فعال" : "غیرفعال"} tone={p.is_enabled ? "green" : "slate"} />,
    },
    {
      key: "actions",
      header: "عملیات",
      render: (p) => (
        <div className="flex items-center gap-1">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openProviderEdit(p)} aria-label={`ویرایش ${p.name}`}>
            <Pencil size={13} aria-hidden />
          </button>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={() => setPDel(p)}
            aria-label={`حذف ${p.name}`}
            disabled={(models.data ?? []).some((m) => m.provider_id === p.id)}
            title={(models.data ?? []).some((m) => m.provider_id === p.id) ? "ابتدا مدل‌های وابسته را حذف کنید" : "حذف"}
          >
            <Trash2 size={13} aria-hidden />
          </button>
        </div>
      ),
    },
  ];

  const providerName = (id: number) => providers.data?.find((p) => p.id === id)?.name ?? `#${faNum(id)}`;

  const modelColumns: Column<ModelOut>[] = [
    { key: "task", header: "وظیفه", render: (m) => <Badge tone="indigo">{TASK_LABELS[m.task] ?? m.task}</Badge> },
    { key: "model_name", header: "مدل", render: (m) => <span dir="ltr" className="text-xs font-medium">{m.model_name}</span> },
    { key: "provider", header: "ارائه‌دهنده", render: (m) => providerName(m.provider_id) },
    { key: "priority", header: "اولویت", render: (m) => <span className="num">{faNum(m.priority)}</span> },
    {
      key: "is_fallback",
      header: "یدکی",
      render: (m) => (m.is_fallback ? <Badge tone="amber">یدکی</Badge> : <span className="text-xs text-slate-400">—</span>),
    },
    { key: "max_tokens", header: "حداکثر توکن", render: (m) => <span className="num text-xs">{faNum(m.max_tokens)}</span> },
    { key: "temperature", header: "temperature", render: (m) => <span className="num text-xs" dir="ltr">{m.temperature}</span> },
    {
      key: "is_enabled",
      header: "وضعیت",
      render: (m) => <StatusPill label={m.is_enabled ? "فعال" : "غیرفعال"} tone={m.is_enabled ? "green" : "slate"} />,
    },
    {
      key: "actions",
      header: "عملیات",
      render: (m) => (
        <div className="flex items-center gap-1">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openModelEdit(m)} aria-label={`ویرایش ${m.model_name}`}>
            <Pencil size={13} aria-hidden />
          </button>
          <button type="button" className="btn btn-danger btn-sm" onClick={() => setMDel(m)} aria-label={`حذف ${m.model_name}`}>
            <Trash2 size={13} aria-hidden />
          </button>
        </div>
      ),
    },
  ];

  const usageData: UsageSummary | null = usage.data;

  return (
    <>
      <div className="space-y-5">
        <SectionCard
          title="ارائه‌دهندگان AI"
          description="کلید API به‌صورت رمزنگاری‌شده ذخیره می‌شود، فقط نوشتنی است و هرگز بازگردانده یا نمایش داده نمی‌شود."
          padded={false}
          actions={
            <>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void runHealthCheck()} disabled={checking}>
                <HeartPulse size={14} aria-hidden className="ml-1" />
                {checking ? "در حال بررسی…" : "بررسی سلامت"}
              </button>
              <button type="button" className="btn btn-primary btn-sm" onClick={openProviderCreate}>
                <Plus size={14} aria-hidden className="ml-1" />
                ارائه‌دهنده جدید
              </button>
            </>
          }
        >
          {providers.loading ? (
            <TableSkeleton rows={3} cols={6} />
          ) : providers.error ? (
            <div className="p-5">
              <ErrorState message={providers.error} onRetry={providers.reload} />
            </div>
          ) : (
            <DataTable
              columns={providerColumns}
              rows={providers.data ?? []}
              keyOf={(p) => p.id}
              emptyTitle="ارائه‌دهنده‌ای ثبت نشده است"
              emptyDescription="برای فعال‌سازی قابلیت‌های AI حداقل یک ارائه‌دهنده با کلید معتبر ثبت کنید."
            />
          )}
        </SectionCard>

        {healthResults && healthResults.length > 0 && (
          <SectionCard title="نتیجه آخرین بررسی سلامت">
            <ul className="grid gap-2 md:grid-cols-2">
              {healthResults.map((r, i) => {
                const name = String(r.provider ?? r.name ?? r.id ?? `#${i + 1}`);
                const ok = r.ok === true || r.status === "healthy" || r.health === "healthy";
                const err = String(r.error ?? r.last_error ?? "");
                return (
                  <li
                    key={i}
                    className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                      ok
                        ? "border-emerald-200 bg-emerald-50 dark:border-emerald-900/50 dark:bg-emerald-950/30"
                        : "border-rose-200 bg-rose-50 dark:border-rose-900/50 dark:bg-rose-950/30"
                    }`}
                  >
                    <span className="font-bold text-slate-700 dark:text-slate-200">{name}</span>
                    <StatusPill label={ok ? "سالم" : "خطا"} tone={ok ? "green" : "red"} />
                    {err && <span className="text-rose-600 dark:text-rose-400">{err}</span>}
                  </li>
                );
              })}
            </ul>
          </SectionCard>
        )}

        <SectionCard
          title="مدل‌های AI"
          description="برای هر وظیفه (تحلیل، امتیازدهی، پیشنهاد، مکالمه…) مدل و اولویت تعیین کنید."
          padded={false}
          actions={
            <button type="button" className="btn btn-primary btn-sm" onClick={openModelCreate}>
              <Plus size={14} aria-hidden className="ml-1" />
              مدل جدید
            </button>
          }
        >
          {models.loading ? (
            <TableSkeleton rows={4} cols={6} />
          ) : models.error ? (
            <div className="p-5">
              <ErrorState message={models.error} onRetry={models.reload} />
            </div>
          ) : (
            <DataTable
              columns={modelColumns}
              rows={models.data ?? []}
              keyOf={(m) => m.id}
              emptyTitle="مدلی ثبت نشده است"
              emptyDescription="بدون مدل فعال، تحلیل و تولید پیشنهاد انجام نمی‌شود."
            />
          )}
        </SectionCard>

        <SectionCard
          title="مصرف AI"
          description="جمع توکن‌ها و هزینه تقریبی به تفکیک وظیفه."
          actions={
            <Select
              aria-label="بازه زمانی مصرف"
              className="w-36 !py-1.5 text-xs"
              options={[
                { value: "7", label: "۷ روز اخیر" },
                { value: "30", label: "۳۰ روز اخیر" },
                { value: "90", label: "۹۰ روز اخیر" },
              ]}
              value={usageDays}
              onChange={(e) => setUsageDays(e.target.value)}
            />
          }
        >
          {usage.loading ? (
            <TableSkeleton rows={3} cols={5} />
          ) : usage.error ? (
            <ErrorState message={usage.error} onRetry={usage.reload} />
          ) : usageData ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <Badge tone="indigo">
                  <Activity size={12} aria-hidden />
                  مجموع فراخوانی‌ها: <span className="num">{faNum(usageData.total_calls ?? 0)}</span>
                </Badge>
                <Badge tone="green">
                  مجموع هزینه تقریبی: <span className="num">${faNum(Number(usageData.total_cost ?? 0).toFixed(4), 4)}</span>
                </Badge>
                <Badge tone="slate">بازه: <span className="num">{faNum(usageData.days ?? 0)}</span> روز</Badge>
              </div>
              {(usageData.by_task?.length ?? 0) === 0 ? (
                <p className="text-xs text-slate-400">در این بازه مصرفی ثبت نشده است.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                        <th className="px-3 py-2 font-medium">وظیفه</th>
                        <th className="px-3 py-2 font-medium">عامل</th>
                        <th className="px-3 py-2 font-medium">توکن ورودی</th>
                        <th className="px-3 py-2 font-medium">توکن خروجی</th>
                        <th className="px-3 py-2 font-medium">فراخوانی</th>
                        <th className="px-3 py-2 font-medium">هزینه تقریبی ($)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {(usageData.by_task ?? []).map((t, i) => (
                        <tr key={`${t.task}-${t.agent}-${i}`}>
                          <td className="px-3 py-2">{TASK_LABELS[t.task] ?? t.task}</td>
                          <td className="px-3 py-2 text-slate-500 dark:text-slate-400">{t.agent || "—"}</td>
                          <td className="num px-3 py-2">{faNum(t.prompt_tokens ?? 0)}</td>
                          <td className="num px-3 py-2">{faNum(t.completion_tokens ?? 0)}</td>
                          <td className="num px-3 py-2">{faNum(t.calls ?? 0)}</td>
                          <td className="num px-3 py-2">{faNum(Number(t.estimated_cost ?? 0).toFixed(4), 4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : null}
        </SectionCard>
      </div>

      {/* Provider modal */}
      <Modal
        open={pModal.open}
        onClose={() => setPModal({ open: false, edit: null })}
        title={pModal.edit ? `ویرایش ارائه‌دهنده: ${pModal.edit.name}` : "ارائه‌دهنده جدید"}
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPModal({ open: false, edit: null })}>
              انصراف
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void saveProvider()} disabled={pSaving}>
              {pSaving ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <div className="grid gap-4">
          <Field label="نام" required>
            <Input value={pForm.name} onChange={(e) => setPForm({ ...pForm, name: e.target.value })} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="نوع">
              <Select options={KIND_OPTIONS} value={pForm.kind} onChange={(e) => setPForm({ ...pForm, kind: e.target.value })} />
            </Field>
            <Field label="آدرس پایه (Base URL)">
              <Input value={pForm.base_url} onChange={(e) => setPForm({ ...pForm, base_url: e.target.value })} dir="ltr" />
            </Field>
          </div>
          <Field
            label="کلید API"
            hint={
              pModal.edit?.has_key
                ? "کلید فعلی به‌صورت رمزنگاری‌شده ذخیره شده و قابل مشاهده نیست. برای تغییر، کلید جدید را وارد کنید؛ خالی بگذارید تا کلید فعلی حفظ شود."
                : "کلید به‌صورت رمزنگاری‌شده ذخیره می‌شود و هرگز در رابط کاربر نمایش داده نمی‌شود."
            }
          >
            <Input
              type="password"
              autoComplete="new-password"
              dir="ltr"
              placeholder={pModal.edit?.has_key ? "•••••••• (ثبت‌شده)" : ""}
              value={pForm.api_key}
              onChange={(e) => setPForm({ ...pForm, api_key: e.target.value })}
            />
          </Field>
          <Toggle checked={pForm.is_enabled} onChange={(v) => setPForm({ ...pForm, is_enabled: v })} label="فعال باشد" />
        </div>
      </Modal>

      <ConfirmDialog
        open={pDel !== null}
        onClose={() => setPDel(null)}
        onConfirm={async () => {
          if (!pDel) return;
          try {
            await api.admin.deleteProvider(pDel.id);
            toast.success("ارائه‌دهنده حذف شد");
            setPDel(null);
            providers.reload();
          } catch (err) {
            toast.error(errMsg(err, "خطا در حذف ارائه‌دهنده"));
          }
        }}
        danger
        title="حذف ارائه‌دهنده"
        message={`آیا از حذف ارائه‌دهنده «${pDel?.name ?? ""}» مطمئن هستید؟`}
        confirmLabel="حذف کن"
      />

      {/* Model modal */}
      <Modal
        open={mModal.open}
        onClose={() => setMModal({ open: false, edit: null })}
        title={mModal.edit ? `ویرایش مدل: ${mModal.edit.model_name}` : "مدل جدید"}
        wide
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setMModal({ open: false, edit: null })}>
              انصراف
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void saveModel()} disabled={mSaving}>
              {mSaving ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="ارائه‌دهنده" required>
            <Select
              options={(providers.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
              value={mForm.provider_id}
              onChange={(e) => setMForm({ ...mForm, provider_id: e.target.value })}
            />
          </Field>
          <Field label="وظیفه" required>
            <Select options={TASK_OPTIONS} value={mForm.task} onChange={(e) => setMForm({ ...mForm, task: e.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="نام مدل" required hint="مثال: gpt-4o-mini یا claude-3-5-haiku">
              <Input value={mForm.model_name} onChange={(e) => setMForm({ ...mForm, model_name: e.target.value })} dir="ltr" />
            </Field>
          </div>
          <Field label="اولویت" hint="عدد کوچک‌تر = اولویت بالاتر">
            <Input type="number" min={1} className="num" value={mForm.priority} onChange={(e) => setMForm({ ...mForm, priority: e.target.value })} />
          </Field>
          <Field label="حداکثر توکن">
            <Input type="number" min={1} className="num" value={mForm.max_tokens} onChange={(e) => setMForm({ ...mForm, max_tokens: e.target.value })} />
          </Field>
          <Field label="temperature">
            <Input type="number" step="0.1" min={0} max={2} className="num" dir="ltr" value={mForm.temperature} onChange={(e) => setMForm({ ...mForm, temperature: e.target.value })} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="هزینه ۱k ورودی ($)">
              <Input type="number" step="0.0001" min={0} className="num" dir="ltr" value={mForm.cost_in} onChange={(e) => setMForm({ ...mForm, cost_in: e.target.value })} />
            </Field>
            <Field label="هزینه ۱k خروجی ($)">
              <Input type="number" step="0.0001" min={0} className="num" dir="ltr" value={mForm.cost_out} onChange={(e) => setMForm({ ...mForm, cost_out: e.target.value })} />
            </Field>
          </div>
          <Toggle checked={mForm.is_fallback} onChange={(v) => setMForm({ ...mForm, is_fallback: v })} label="مدل یدکی (fallback)" />
          <Toggle checked={mForm.is_enabled} onChange={(v) => setMForm({ ...mForm, is_enabled: v })} label="فعال باشد" />
        </div>
      </Modal>

      <ConfirmDialog
        open={mDel !== null}
        onClose={() => setMDel(null)}
        onConfirm={async () => {
          if (!mDel) return;
          try {
            await api.admin.deleteModel(mDel.id);
            toast.success("مدل حذف شد");
            setMDel(null);
            models.reload();
          } catch (err) {
            toast.error(errMsg(err, "خطا در حذف مدل"));
          }
        }}
        danger
        title="حذف مدل"
        message={`آیا از حذف مدل «${mDel?.model_name ?? ""}» مطمئن هستید؟`}
        confirmLabel="حذف کن"
      />
    </>
  );
}

// ==========================================================================
//  Tab: Automation policies
// ==========================================================================

const SCOPE_OPTIONS = [
  { value: "global", label: "سراسری" },
  { value: "source", label: "به تفکیک منبع" },
  { value: "service_category", label: "به تفکیک دسته خدمت" },
];

const APPROVAL_MODE_OPTIONS = Object.entries(APPROVAL_MODE_LABELS).map(([value, label]) => ({ value, label }));

const emptyPolicy = {
  scope: "global",
  scope_ref: "",
  approval_mode: "A_manual",
  auto_submit_enabled: false,
  min_score_auto_submit: "85",
  max_auto_submits_per_day: "5",
  auto_reply_intents: "",
  conversation_auto_enabled: false,
  followup_enabled: false,
  followup_intervals_hours: "48, 96",
  max_followups: "2",
  daily_action_limits: "{}",
  is_active: true,
};

type PolicyForm = typeof emptyPolicy;

function policyToForm(p: PolicyOut): PolicyForm {
  return {
    scope: p.scope || "global",
    scope_ref: p.scope_ref ?? "",
    approval_mode: p.approval_mode || "A_manual",
    auto_submit_enabled: p.auto_submit_enabled,
    min_score_auto_submit: String(p.min_score_auto_submit ?? 85),
    max_auto_submits_per_day: String(p.max_auto_submits_per_day ?? 5),
    auto_reply_intents: (p.auto_reply_intents ?? []).join(", "),
    conversation_auto_enabled: p.conversation_auto_enabled,
    followup_enabled: p.followup_enabled,
    followup_intervals_hours: (p.followup_intervals_hours ?? []).join(", "),
    max_followups: String(p.max_followups ?? 2),
    daily_action_limits: jsonStr(p.daily_action_limits ?? {}),
    is_active: p.is_active,
  };
}

function PoliciesTab() {
  const toast = useToast();
  const policies = useApi(() => api.admin.policies(), []);
  const [modal, setModal] = useState<{ open: boolean; edit: PolicyOut | null }>({ open: false, edit: null });
  const [form, setForm] = useState<PolicyForm>(emptyPolicy);
  const [saving, setSaving] = useState(false);
  const [del, setDel] = useState<PolicyOut | null>(null);
  const [deleting, setDeleting] = useState(false);

  const openCreate = () => {
    setForm(emptyPolicy);
    setModal({ open: true, edit: null });
  };

  const save = async () => {
    const limits = parseJsonField<Record<string, unknown>>(form.daily_action_limits, {});
    if (!limits.ok) return void toast.error(`محدودیت‌های روزانه: ${limits.error}`);
    const body = {
      scope: form.scope,
      scope_ref: form.scope_ref.trim(),
      approval_mode: form.approval_mode,
      auto_submit_enabled: form.auto_submit_enabled,
      min_score_auto_submit: Number(form.min_score_auto_submit) || 0,
      max_auto_submits_per_day: Number(form.max_auto_submits_per_day) || 0,
      auto_reply_intents: commaToList(form.auto_reply_intents),
      conversation_auto_enabled: form.conversation_auto_enabled,
      followup_enabled: form.followup_enabled,
      followup_intervals_hours: commaNums(form.followup_intervals_hours),
      max_followups: Number(form.max_followups) || 0,
      daily_action_limits: limits.value,
      is_active: form.is_active,
    };
    setSaving(true);
    try {
      if (modal.edit) await api.admin.updatePolicy(modal.edit.id, body);
      else await api.admin.createPolicy(body);
      toast.success(modal.edit ? "سیاست به‌روزرسانی شد" : "سیاست جدید ایجاد شد");
      setModal({ open: false, edit: null });
      policies.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره سیاست"));
    } finally {
      setSaving(false);
    }
  };

  const doDelete = async () => {
    if (!del) return;
    setDeleting(true);
    try {
      await api.admin.deletePolicy(del.id);
      toast.success("سیاست حذف شد");
      setDel(null);
      policies.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در حذف سیاست"));
    } finally {
      setDeleting(false);
    }
  };

  const columns: Column<PolicyOut>[] = [
    { key: "id", header: "شناسه", render: (p) => <span className="num">#{faNum(p.id)}</span> },
    {
      key: "scope",
      header: "دامنه",
      render: (p) => (
        <div className="flex items-center gap-1">
          <Badge tone={p.scope === "global" ? "indigo" : "sky"}>
            {SCOPE_OPTIONS.find((s) => s.value === p.scope)?.label ?? p.scope}
          </Badge>
          {p.scope_ref && <span className="num text-xs text-slate-500" dir="ltr">{p.scope_ref}</span>}
        </div>
      ),
    },
    {
      key: "approval_mode",
      header: "حالت تأیید",
      render: (p) => (
        <StatusPill
          label={APPROVAL_MODE_LABELS[p.approval_mode] ?? p.approval_mode}
          tone={p.approval_mode === "C_autonomous" ? "red" : p.approval_mode === "B_conditional_auto" ? "amber" : "green"}
        />
      ),
    },
    {
      key: "auto_submit",
      header: "ارسال خودکار",
      render: (p) =>
        p.auto_submit_enabled ? (
          <span className="num text-xs">
            فعال — امتیاز ≥ {faNum(p.min_score_auto_submit)}، حداکثر {faNum(p.max_auto_submits_per_day)} در روز
          </span>
        ) : (
          <span className="text-xs text-slate-400">غیرفعال</span>
        ),
    },
    {
      key: "followup",
      header: "پیگیری خودکار",
      render: (p) =>
        p.followup_enabled ? (
          <span className="num text-xs">
            هر {(p.followup_intervals_hours ?? []).map((h) => faNum(h)).join(" و ")} ساعت — حداکثر {faNum(p.max_followups)} بار
          </span>
        ) : (
          <span className="text-xs text-slate-400">غیرفعال</span>
        ),
    },
    {
      key: "conversation",
      header: "مکالمه خودکار",
      render: (p) => <StatusPill label={p.conversation_auto_enabled ? "فعال" : "غیرفعال"} tone={p.conversation_auto_enabled ? "green" : "slate"} />,
    },
    {
      key: "is_active",
      header: "وضعیت",
      render: (p) => <StatusPill label={p.is_active ? "فعال" : "غیرفعال"} tone={p.is_active ? "green" : "slate"} />,
    },
    {
      key: "actions",
      header: "عملیات",
      render: (p) => (
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setForm(policyToForm(p));
              setModal({ open: true, edit: p });
            }}
            aria-label={`ویرایش سیاست #${p.id}`}
          >
            <Pencil size={13} aria-hidden />
          </button>
          {p.scope !== "global" && (
            <button type="button" className="btn btn-danger btn-sm" onClick={() => setDel(p)} aria-label={`حذف سیاست #${p.id}`}>
              <Trash2 size={13} aria-hidden />
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <SectionCard
        title="سیاست‌های خودکارسازی"
        description="سطح خودمختاری AI را برای ارسال پیشنهاد، مکالمه و پیگیری تعیین کنید. سیاست سراسری قابل حذف نیست."
        padded={false}
        actions={
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
            <Plus size={14} aria-hidden className="ml-1" />
            سیاست جدید
          </button>
        }
      >
        {policies.loading ? (
          <TableSkeleton rows={3} cols={6} />
        ) : policies.error ? (
          <div className="p-5">
            <ErrorState message={policies.error} onRetry={policies.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={policies.data ?? []}
            keyOf={(p) => p.id}
            emptyTitle="سیاستی ثبت نشده است"
            emptyDescription="حداقل یک سیاست سراسری برای کنترل خودکارسازی لازم است."
          />
        )}
      </SectionCard>

      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false, edit: null })}
        title={modal.edit ? `ویرایش سیاست #${faNum(modal.edit.id)}` : "سیاست جدید"}
        wide
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setModal({ open: false, edit: null })}>
              انصراف
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={saving}>
              {saving ? "در حال ذخیره…" : "ذخیره"}
            </button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="دامنه">
            <Select options={SCOPE_OPTIONS} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} />
          </Field>
          <Field label="مرجع دامنه" hint={form.scope === "global" ? "برای سیاست سراسری خالی بگذارید." : "کلید منبع یا دسته خدمت"}>
            <Input value={form.scope_ref} onChange={(e) => setForm({ ...form, scope_ref: e.target.value })} dir="ltr" disabled={form.scope === "global"} />
          </Field>
          <Field label="حالت تأیید" required hint="A = تأیید دستی همه پیشنهادهای ارسالی؛ B = خودکار مشروط؛ C = خودمختار کامل.">
            <Select options={APPROVAL_MODE_OPTIONS} value={form.approval_mode} onChange={(e) => setForm({ ...form, approval_mode: e.target.value })} />
          </Field>
          <div className="pb-1.5">
            <Toggle checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="سیاست فعال باشد" />
          </div>

          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <Toggle checked={form.auto_submit_enabled} onChange={(v) => setForm({ ...form, auto_submit_enabled: v })} label="ارسال خودکار پیشنهاد" />
            {form.auto_submit_enabled && (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <Field label="حداقل امتیاز">
                  <Input type="number" min={0} max={100} className="num" value={form.min_score_auto_submit} onChange={(e) => setForm({ ...form, min_score_auto_submit: e.target.value })} />
                </Field>
                <Field label="حداکثر در روز">
                  <Input type="number" min={0} className="num" value={form.max_auto_submits_per_day} onChange={(e) => setForm({ ...form, max_auto_submits_per_day: e.target.value })} />
                </Field>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <Toggle checked={form.followup_enabled} onChange={(v) => setForm({ ...form, followup_enabled: v })} label="پیگیری خودکار" />
            {form.followup_enabled && (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <Field label="فاصله‌ها (ساعت، با کاما)">
                  <Input className="num" dir="ltr" value={form.followup_intervals_hours} onChange={(e) => setForm({ ...form, followup_intervals_hours: e.target.value })} />
                </Field>
                <Field label="حداکثر پیگیری">
                  <Input type="number" min={0} className="num" value={form.max_followups} onChange={(e) => setForm({ ...form, max_followups: e.target.value })} />
                </Field>
              </div>
            )}
          </div>

          <div className="sm:col-span-2 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <Toggle checked={form.conversation_auto_enabled} onChange={(v) => setForm({ ...form, conversation_auto_enabled: v })} label="پاسخ خودکار در مکالمات" />
            {form.conversation_auto_enabled && (
              <div className="mt-3">
                <Field label="قصد‌های مجاز برای پاسخ خودکار" hint={`با کاما جدا کنید؛ مقادیر مجاز: ${Object.keys(INTENT_KEYS_HINT).join(", ")}`}>
                  <Input dir="ltr" value={form.auto_reply_intents} onChange={(e) => setForm({ ...form, auto_reply_intents: e.target.value })} />
                </Field>
              </div>
            )}
          </div>

          <div className="sm:col-span-2">
            <Field label="محدودیت‌های روزانه (JSON)" hint='مثال: {"max_messages": 50, "max_analyses": 100}'>
              <Textarea rows={3} dir="ltr" className="num text-xs" value={form.daily_action_limits} onChange={(e) => setForm({ ...form, daily_action_limits: e.target.value })} />
            </Field>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={del !== null}
        onClose={() => setDel(null)}
        onConfirm={() => void doDelete()}
        busy={deleting}
        danger
        title="حذف سیاست"
        message={`آیا از حذف سیاست #${faNum(del?.id ?? 0)} مطمئن هستید؟`}
        confirmLabel="حذف کن"
      />
    </>
  );
}

const INTENT_KEYS_HINT: Record<string, boolean> = {
  interested: true,
  details: true,
  technical: true,
  price: true,
  delivery: true,
  meeting: true,
  portfolio: true,
  clarification: true,
  general: true,
};

// ==========================================================================
//  Tab: Settings (scoring weights + telegram bot)
// ==========================================================================

const DEFAULT_WEIGHTS: Record<string, number> = {
  service_compatibility: 25,
  technical_feasibility: 20,
  business_potential: 20,
  requirement_clarity: 10,
  budget_attractiveness: 10,
  competition_timing: 10,
  credibility: 5,
};

const WEIGHT_LABELS: Record<string, string> = SCORING_WEIGHT_LABELS;

function SettingsTab() {
  const toast = useToast();
  const settings = useApi(() => api.admin.settings(), []);
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [loaded, setLoaded] = useState(false);
  const [savingW, setSavingW] = useState(false);

  const [tgEnabled, setTgEnabled] = useState(false);
  const [tgChatId, setTgChatId] = useState("");
  const [tgToken, setTgToken] = useState("");
  const [savingTg, setSavingTg] = useState(false);

  const [aiEngine, setAiEngine] = useState("local");
  const [builderEngine, setBuilderEngine] = useState("local");
  const [savingEngine, setSavingEngine] = useState(false);

  useEffect(() => {
    const s = settings.data;
    if (s && !loaded) {
      const w = { ...DEFAULT_WEIGHTS, ...(s.scoring_weights ?? {}) };
      setWeights(Object.fromEntries(Object.entries(w).map(([k, v]) => [k, String(v ?? 0)])));
      setTgEnabled(s.telegram_bot?.enabled ?? false);
      setTgChatId(s.telegram_bot?.chat_id ?? "");
      setAiEngine(s.engine?.ai_engine ?? "local");
      setBuilderEngine(s.engine?.builder_engine ?? "local");
      setLoaded(true);
    }
  }, [settings.data, loaded]);

  const keys = useMemo(() => Object.keys(WEIGHT_LABELS), []);
  const sum = keys.reduce((acc, k) => acc + (Number(weights[k]) || 0), 0);

  const saveWeights = async () => {
    const parsed: Record<string, number> = {};
    for (const k of keys) {
      const n = Number(weights[k]);
      if (!Number.isFinite(n) || n < 0) return void toast.error(`وزن «${WEIGHT_LABELS[k]}» نامعتبر است`);
      parsed[k] = n;
    }
    if (sum !== 100) return void toast.error("مجموع وزن‌ها باید دقیقاً ۱۰۰ باشد");
    setSavingW(true);
    try {
      await api.admin.setScoringWeights(parsed);
      toast.success("وزن‌های امتیازدهی ذخیره شد");
      settings.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره وزن‌ها"));
    } finally {
      setSavingW(false);
    }
  };

  const saveTelegram = async () => {
    setSavingTg(true);
    try {
      await api.admin.setTelegramBot({
        ...(tgToken.trim() ? { bot_token: tgToken.trim() } : {}),
        chat_id: tgChatId.trim(),
        enabled: tgEnabled,
      });
      toast.success("تنظیمات بات تلگرام ذخیره شد");
      setTgToken("");
      settings.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره تنظیمات تلگرام"));
    } finally {
      setSavingTg(false);
    }
  };

  const saveEngine = async () => {
    setSavingEngine(true);
    try {
      await api.admin.setEngine({ ai_engine: aiEngine, builder_engine: builderEngine });
      toast.success("موتورهای سامانه ذخیره شد");
      settings.reload();
    } catch (err) {
      toast.error(errMsg(err, "خطا در ذخیره موتور"));
    } finally {
      setSavingEngine(false);
    }
  };

  if (settings.loading) return <CardSkeleton count={2} />;
  if (settings.error) return <ErrorState message={settings.error} onRetry={settings.reload} />;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <SectionCard
        title="وزن‌های امتیازدهی سرنخ"
        description="مجموع وزن‌ها باید دقیقاً ۱۰۰ باشد. تغییر وزن‌ها روی امتیازدهی تحلیل‌های بعدی اثر می‌گذارد."
      >
        <div className="space-y-3">
          {keys.map((k) => (
            <div key={k} className="flex items-center gap-3">
              <label className="label mb-0 w-40 shrink-0" htmlFor={`w-${k}`}>
                {WEIGHT_LABELS[k]}
              </label>
              <input
                id={`w-${k}`}
                type="number"
                min={0}
                max={100}
                className="input num w-24"
                value={weights[k] ?? ""}
                onChange={(e) => setWeights((prev) => ({ ...prev, [k]: e.target.value }))}
              />
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800" aria-hidden>
                <div
                  className="h-full rounded-full bg-primary-500 transition-all"
                  style={{ width: `${Math.min(100, Math.max(0, Number(weights[k]) || 0))}%` }}
                />
              </div>
              <span className="num w-10 text-left text-xs text-slate-400">{faNum(Number(weights[k]) || 0)}٪</span>
            </div>
          ))}
          <div className="flex items-center justify-between pt-2">
            <p className={`num text-sm font-bold ${sum === 100 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
              مجموع: {faNum(sum)} {sum === 100 ? "✓" : `(باید ${faNum(100)} باشد)`}
            </p>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void saveWeights()} disabled={savingW || sum !== 100}>
              <SlidersHorizontal size={14} aria-hidden className="ml-1" />
              {savingW ? "در حال ذخیره…" : "ذخیره وزن‌ها"}
            </button>
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="بات تلگرام"
        description="کانال اطلاع‌رسانی اعلان‌های فوری. توکن بات فقط نوشتنی است، رمزنگاری‌شده ذخیره می‌شود و هرگز نمایش داده نمی‌شود."
      >
        <div className="space-y-4">
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-500 dark:text-slate-400">وضعیت توکن فعلی:</span>
            {settings.data?.telegram_bot?.has_token ? (
              <Badge tone="green">
                <KeyRound size={12} aria-hidden />
                ثبت‌شده (رمزنگاری‌شده)
              </Badge>
            ) : (
              <Badge tone="red">
                <KeyRound size={12} aria-hidden />
                ثبت نشده
              </Badge>
            )}
          </div>
          <Toggle checked={tgEnabled} onChange={setTgEnabled} label="ارسال اعلان‌های تلگرام فعال باشد" />
          <Field label="شناسه گفتگو (Chat ID)">
            <Input className="num" dir="ltr" value={tgChatId} onChange={(e) => setTgChatId(e.target.value)} />
          </Field>
          <Field
            label="توکن بات"
            hint={
              settings.data?.telegram_bot?.has_token
                ? "برای تغییر، توکن جدید را وارد کنید؛ خالی بگذارید تا توکن فعلی حفظ شود."
                : "توکن را از BotFather دریافت کنید."
            }
          >
            <Input
              type="password"
              autoComplete="new-password"
              dir="ltr"
              placeholder={settings.data?.telegram_bot?.has_token ? "•••••••• (ثبت‌شده)" : ""}
              value={tgToken}
              onChange={(e) => setTgToken(e.target.value)}
            />
          </Field>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => void saveTelegram()} disabled={savingTg}>
            <Bot size={14} aria-hidden className="ml-1" />
            {savingTg ? "در حال ذخیره…" : "ذخیره تنظیمات تلگرام"}
          </button>
        </div>
      </SectionCard>

      <SectionCard
        title="موتورهای هوشمند سامانه"
        description="پیش‌فرض سامانه روی موتورهای داخلی خودش کار می‌کند و به هیچ مدل پولی وابسته نیست. حالت خارجی فقط یک افزونه اختیاری است که باید اول کانکتورش در تب «ایجنت‌های کدنویسی» یا «ارائه‌دهندگان AI» ساخته و فعال شود."
      >
        <div className="space-y-4">
          <Field label="موتور تحلیل، پروپوزال و بازاریابی" hint="«محلی» یعنی قوانین و الگوهای داخلی فایا؛ «خارجی» یعنی مدل‌های پولی؛ «خودکار» یعنی در صورت نبود کلید معتبر به موتور محلی برمی‌گردد.">
            <Select
              value={aiEngine}
              onChange={(e) => setAiEngine(e.target.value)}
              options={[
                { value: "local", label: "محلی (بدون وابستگی به مدل پولی)" },
                { value: "ai", label: "مدل هوش مصنوعی خارجی" },
                { value: "auto", label: "خودکار (خارجی در صورت موجود بودن)" },
              ]}
            />
          </Field>
          <Field label="سازنده پروژه (ایجنت ساخت)" hint="«فایا ایجنت» برنامه ساخت را می‌چیند، خروجی را تولید و خودکار بررسی می‌کند و برای بازبینی انسانی می‌گذارد. «ایجنت کدنویسی خارجی» فقط وقتی کار می‌کند که کانکتورش فعال باشد.">
            <Select
              value={builderEngine}
              onChange={(e) => setBuilderEngine(e.target.value)}
              options={[
                { value: "local", label: "فایا ایجنت — سازنده محلی (پیش‌فرض)" },
                { value: "external", label: "ایجنت کدنویسی خارجی (افزونه)" },
                { value: "auto", label: "خودکار (خارجی در صورت فعال بودن کانکتور)" },
              ]}
            />
          </Field>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="slate">
              <Cpu size={12} aria-hidden />
              تحلیل: {AI_ENGINE_LABELS[aiEngine] ?? aiEngine}
            </Badge>
            <Badge tone="slate">
              <Bot size={12} aria-hidden />
              سازنده: {BUILDER_ENGINE_LABELS[builderEngine] ?? builderEngine}
            </Badge>
          </div>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => void saveEngine()} disabled={savingEngine}>
            <Save size={14} aria-hidden className="ml-1" />
            {savingEngine ? "در حال ذخیره…" : "ذخیره موتورهای سامانه"}
          </button>
        </div>
      </SectionCard>
    </div>
  );
}

// ==========================================================================
//  Tab: Audit logs
// ==========================================================================

function AuditTab() {
  const logs = useApi(() => api.admin.auditLogs(300), []);
  const [filter, setFilter] = useState("");

  const rows = useMemo(() => {
    const all = logs.data ?? [];
    const f = filter.trim().toLowerCase();
    if (!f) return all;
    return all.filter(
      (l) =>
        (l.action ?? "").toLowerCase().includes(f) ||
        (l.entity_type ?? "").toLowerCase().includes(f) ||
        (l.user ?? "").toLowerCase().includes(f)
    );
  }, [logs.data, filter]);

  const columns: Column<AuditLogOut>[] = [
    { key: "id", header: "شناسه", render: (l) => <span className="num text-xs">#{faNum(l.id)}</span> },
    {
      key: "action",
      header: "اقدام",
      render: (l) => <span dir="ltr" className="text-xs font-medium">{l.action}</span>,
    },
    {
      key: "entity",
      header: "موجودیت",
      render: (l) => (
        <span dir="ltr" className="num text-xs text-slate-500 dark:text-slate-400">
          {l.entity_type}
          {l.entity_id != null ? ` #${l.entity_id}` : ""}
        </span>
      ),
    },
    {
      key: "user",
      header: "کاربر",
      render: (l) => <span className="text-xs">{l.user ?? "سیستم"}</span>,
    },
    {
      key: "created_at",
      header: "زمان",
      render: (l) => <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(l.created_at)}</span>,
      sortValue: (l) => l.created_at ?? "",
    },
    {
      key: "detail",
      header: "جزئیات",
      render: (l) => {
        const d = jsonStr(l.detail ?? {});
        return (
          <span dir="ltr" className="block max-w-xs truncate text-[11px] text-slate-400" title={d}>
            {d === "{}" ? "—" : d}
          </span>
        );
      },
    },
  ];

  return (
    <SectionCard
      title="لاگ ممیزی"
      description="همه اقدامات حساس مدیریتی و سیستمی با کاربر و زمان ثبت می‌شوند."
      padded={false}
      actions={
        <Input
          aria-label="جستجو در لاگ ممیزی"
          className="w-52 !py-1.5 text-xs"
          placeholder="فیلتر: action / entity / user"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      }
    >
      {logs.loading ? (
        <TableSkeleton rows={8} cols={5} />
      ) : logs.error ? (
        <div className="p-5">
          <ErrorState message={logs.error} onRetry={logs.reload} />
        </div>
      ) : (
        <DataTable
          columns={columns}
          rows={rows}
          keyOf={(l) => l.id}
          clientSort
          emptyTitle="لاگی یافت نشد"
          emptyDescription="با انجام اولین اقدام مدیریتی، رکوردهای ممیزی اینجا ثبت می‌شوند."
        />
      )}
    </SectionCard>
  );
}

// ==========================================================================
//  Tab: Acceptance overview
// ==========================================================================

function AcceptanceTab() {
  const acceptance = useApi(() => api.admin.acceptance(), []);
  const sources = useApi(() => api.sources.list(), []);

  const sourceName = (id: number) => {
    const s = sources.data?.find((x) => x.id === id);
    return s?.name_fa ?? `#${faNum(id)}`;
  };

  const records: AcceptanceRecord[] = useMemo(() => acceptance.data?.sources ?? [], [acceptance.data]);

  const columns: Column<AcceptanceRecord>[] = [
    { key: "source", header: "منبع", render: (r) => sourceName(r.source_id) },
    {
      key: "capability",
      header: "قابلیت",
      render: (r) => <Badge tone="indigo">{CAPABILITY_LABELS[r.capability] ?? r.capability}</Badge>,
    },
    {
      key: "status",
      header: "نتیجه",
      render: (r) => (
        <StatusPill label={ACCEPTANCE_STATUS_LABELS[r.status] ?? r.status} tone={ACCEPTANCE_STATUS_TONES[r.status] ?? "slate"} />
      ),
    },
    {
      key: "tested_at",
      header: "زمان آزمون",
      render: (r) => <span className="num text-xs text-slate-500 dark:text-slate-400">{formatDateTime(r.tested_at)}</span>,
      sortValue: (r) => r.tested_at ?? "",
    },
    {
      key: "notes",
      header: "یادداشت",
      render: (r) =>
        r.notes ? (
          <span className="block max-w-sm truncate text-xs text-slate-600 dark:text-slate-300" title={r.notes}>
            {r.notes}
          </span>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  const grouped = useMemo(() => {
    const bySource = new Map<number, AcceptanceRecord[]>();
    for (const r of records) {
      const arr = bySource.get(r.source_id) ?? [];
      arr.push(r);
      bySource.set(r.source_id, arr);
    }
    return Array.from(bySource.entries());
  }, [records]);

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {grouped.map(([sourceId, recs]) => {
          const passed = recs.filter((r) => r.status === "passed").length;
          const failed = recs.filter((r) => r.status === "failed").length;
          return (
            <div key={sourceId} className="card p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="truncate text-sm font-bold text-slate-800 dark:text-slate-100">{sourceName(sourceId)}</p>
                <Briefcase size={16} className="shrink-0 text-slate-400" aria-hidden />
              </div>
              <div className="num mt-2 flex flex-wrap gap-1 text-[11px]">
                <Badge tone="green">{faNum(passed)} قبول</Badge>
                {failed > 0 && <Badge tone="red">{faNum(failed)} رد</Badge>}
                <Badge tone="slate">{faNum(recs.length)} آزمون</Badge>
              </div>
            </div>
          );
        })}
        {grouped.length === 0 && !acceptance.loading && (
          <div className="sm:col-span-2 lg:col-span-4">
            <EmptyState
              icon={<Cpu size={36} strokeWidth={1.5} aria-hidden />}
              title="آزمون پذیرشی ثبت نشده است"
              description="از صفحه «منابع» برای هر منبع آزمون پذیرش اجرا کنید."
            />
          </div>
        )}
      </div>

      <SectionCard title="جزئیات آزمون‌های پذیرش" description="نتیجه همه gateها به تفکیک منبع و قابلیت." padded={false}>
        {acceptance.loading ? (
          <TableSkeleton rows={6} cols={5} />
        ) : acceptance.error ? (
          <div className="p-5">
            <ErrorState message={acceptance.error} onRetry={acceptance.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={records}
            keyOf={(r) => r.id}
            clientSort
            emptyTitle="رکوردی وجود ندارد"
            emptyDescription="پس از اجرای آزمون پذیرش از صفحه منابع، نتایج اینجا نمایش داده می‌شود."
          />
        )}
      </SectionCard>
    </div>
  );
}
