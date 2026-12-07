"use client";

import { useState } from "react";
import { Bot, HeartPulse, KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { DataTable, type Column } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { TableSkeleton } from "@/components/Loading";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { Field, Input, Toggle } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { ApiError, api, type CodingAgentOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { HEALTH_LABELS, HEALTH_TONES } from "@/lib/labels";

interface ConnectorForm {
  agent_key: string;
  display_name: string;
  base_url: string;
  dispatch_path: string;
  health_path: string;
  token: string;
  timeout_seconds: string;
  is_enabled: boolean;
}

const emptyConnector: ConnectorForm = {
  agent_key: "mcp_coding_agent",
  display_name: "",
  base_url: "",
  dispatch_path: "/v1/tasks",
  health_path: "/health",
  token: "",
  timeout_seconds: "20",
  is_enabled: false,
};

function toForm(c: CodingAgentOut): ConnectorForm {
  return {
    agent_key: c.agent_key,
    display_name: c.display_name,
    base_url: c.base_url,
    dispatch_path: c.dispatch_path || "/v1/tasks",
    health_path: c.health_path || "/health",
    token: "",
    timeout_seconds: String(c.timeout_seconds),
    is_enabled: c.is_enabled,
  };
}

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.detail : fallback;
}

export function CodingAgentsTab() {
  const toast = useToast();
  const agents = useApi(() => api.admin.codingAgents(), []);
  const [modal, setModal] = useState<{ open: boolean; edit: CodingAgentOut | null }>({
    open: false,
    edit: null,
  });
  const [form, setForm] = useState<ConnectorForm>(emptyConnector);
  const [saving, setSaving] = useState(false);
  const [del, setDel] = useState<CodingAgentOut | null>(null);
  const [checking, setChecking] = useState<number | null>(null);

  const openCreate = () => {
    setForm(emptyConnector);
    setModal({ open: true, edit: null });
  };

  const openEdit = (c: CodingAgentOut) => {
    setForm(toForm(c));
    setModal({ open: true, edit: c });
  };

  const save = async () => {
    if (!form.agent_key.trim()) {
      toast.error("کلید ایجنت را وارد کنید");
      return;
    }
    const body: Record<string, unknown> = {
      agent_key: form.agent_key.trim(),
      display_name: form.display_name.trim(),
      base_url: form.base_url.trim(),
      dispatch_path: form.dispatch_path.trim() || "/v1/tasks",
      health_path: form.health_path.trim() || "/health",
      timeout_seconds: Number(form.timeout_seconds) || 20,
      is_enabled: form.is_enabled,
    };
    if (form.token.trim()) body.token = form.token.trim();
    setSaving(true);
    try {
      if (modal.edit) await api.admin.updateCodingAgent(modal.edit.id, body);
      else await api.admin.createCodingAgent(body);
      toast.success(modal.edit ? "ایجنت به‌روزرسانی شد" : "ایجنت ثبت شد");
      setModal({ open: false, edit: null });
      agents.reload();
    } catch (err) {
      toast.error(message(err, "ذخیره ایجنت ناموفق بود"));
    } finally {
      setSaving(false);
    }
  };

  const runCheck = async (c: CodingAgentOut) => {
    setChecking(c.id);
    try {
      const res = await api.admin.checkCodingAgent(c.id);
      if (res.ok) toast.success(res.detail);
      else toast.error(res.detail);
      agents.reload();
    } catch (err) {
      toast.error(message(err, "بررسی اتصال ناموفق بود"));
    } finally {
      setChecking(null);
    }
  };

  const columns: Column<CodingAgentOut>[] = [
    {
      key: "display_name",
      header: "ایجنت",
      render: (c) => (
        <div>
          <div className="font-medium">{c.display_name || "بی‌نام"}</div>
          <div dir="ltr" className="text-xs text-slate-500 dark:text-slate-400">
            {c.agent_key}
          </div>
        </div>
      ),
    },
    {
      key: "base_url",
      header: "آدرس ارجاع",
      render: (c) => (
        <span dir="ltr" className="text-xs text-slate-500 dark:text-slate-400">
          {c.base_url ? `${c.base_url}${c.dispatch_path}` : "—"}
        </span>
      ),
    },
    {
      key: "is_usable",
      header: "آماده ارجاع",
      render: (c) =>
        c.is_usable ? <Badge tone="green">آماده</Badge> : <Badge tone="amber">آماده نیست</Badge>,
    },
    {
      key: "has_token",
      header: "توکن",
      render: (c) =>
        c.has_token ? (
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
      key: "health_status",
      header: "سلامت",
      render: (c) => (
        <StatusPill
          label={HEALTH_LABELS[c.health_status] ?? c.health_status ?? "نامشخص"}
          tone={HEALTH_TONES[c.health_status] ?? "slate"}
          title={c.last_error || undefined}
        />
      ),
    },
    {
      key: "last_dispatch_ref",
      header: "آخرین ارجاع",
      render: (c) =>
        c.last_dispatch_ref ? (
          <span dir="ltr" className="text-xs">
            {c.last_dispatch_ref}
          </span>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: "last_checked_at",
      header: "آخرین بررسی",
      render: (c) => (
        <span className="num text-xs text-slate-500 dark:text-slate-400">
          {formatDateTime(c.last_checked_at)}
        </span>
      ),
    },
    {
      key: "is_enabled",
      header: "وضعیت",
      render: (c) => (
        <StatusPill label={c.is_enabled ? "فعال" : "غیرفعال"} tone={c.is_enabled ? "green" : "slate"} />
      ),
    },
    {
      key: "actions",
      header: "عملیات",
      render: (c) => (
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void runCheck(c)}
            disabled={checking === c.id}
            aria-label={`بررسی اتصال ${c.agent_key}`}
          >
            <HeartPulse size={13} aria-hidden className="ml-1" />
            {checking === c.id ? "در حال بررسی…" : "بررسی اتصال"}
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => openEdit(c)}
            aria-label={`ویرایش ${c.agent_key}`}
          >
            <Pencil size={13} aria-hidden />
          </button>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={() => setDel(c)}
            aria-label={`حذف ${c.agent_key}`}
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
        title="ایجنت‌های کدنویسی"
        description="بریف تأیید‌شده فقط به ایجنتی ارسال می‌شود که فعال باشد و خودش پاسخ دهد؛ تا وقتی endpoint شناسه تسک را برنگرداند، تسک «ارجاع‌شده» نمی‌شود. توکن رمزنگاری‌شده ذخیره می‌شود و هرگز نمایش داده نمی‌شود."
        padded={false}
        actions={
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
            <Plus size={14} aria-hidden className="ml-1" />
            ایجنت جدید
          </button>
        }
      >
        {agents.loading ? (
          <TableSkeleton rows={3} cols={6} />
        ) : agents.error ? (
          <ErrorState message={agents.error} onRetry={agents.reload} />
        ) : (agents.data ?? []).length === 0 ? (
          <EmptyState
            icon={<Bot size={36} strokeWidth={1.5} aria-hidden />}
            title="هنوز ایجنتی ثبت نشده"
            description="تا زمانی که یک ایجنت فعال و آماده ثبت نشود، تسک‌های تأییدشده در وضعیت «آماده» می‌مانند و تحویل پروژه دستی پیش می‌رود."
          />
        ) : (
          <DataTable columns={columns} rows={agents.data ?? []} keyOf={(c) => c.id} />
        )}
      </SectionCard>

      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false, edit: null })}
        title={modal.edit ? `ویرایش ایجنت: ${modal.edit.agent_key}` : "ایجنت جدید"}
        wide
        footer={
          <>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setModal({ open: false, edit: null })}
            >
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
            <Field
              label="کلید ایجنت"
              required
              hint="همان کلیدی است که روی تسک نوشته می‌شود؛ پیش‌فرض mcp_coding_agent."
            >
              <Input
                dir="ltr"
                value={form.agent_key}
                onChange={(e) => setForm({ ...form, agent_key: e.target.value })}
              />
            </Field>
            <Field label="نام نمایشی">
              <Input
                value={form.display_name}
                onChange={(e) => setForm({ ...form, display_name: e.target.value })}
              />
            </Field>
          </div>
          <Field label="آدرس پایه" required hint="با http:// یا https:// شروع شود؛ مسیرهای ارجاع و سلامت به آن اضافه می‌شوند.">
            <Input
              dir="ltr"
              placeholder="https://agent.internal:8443"
              value={form.base_url}
              onChange={(e) => setForm({ ...form, base_url: e.target.value })}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="مسیر ارجاع">
              <Input
                dir="ltr"
                value={form.dispatch_path}
                onChange={(e) => setForm({ ...form, dispatch_path: e.target.value })}
              />
            </Field>
            <Field label="مسیر سلامت">
              <Input
                dir="ltr"
                value={form.health_path}
                onChange={(e) => setForm({ ...form, health_path: e.target.value })}
              />
            </Field>
            <Field label="مهلت (ثانیه)">
              <Input
                dir="ltr"
                type="number"
                min={3}
                max={300}
                value={form.timeout_seconds}
                onChange={(e) => setForm({ ...form, timeout_seconds: e.target.value })}
              />
            </Field>
          </div>
          <Field
            label="توکن دسترسی"
            hint={
              modal.edit?.has_token
                ? "توکن فعلی رمزنگاری‌شده است و قابل مشاهده نیست. برای تعویض توکن جدید را وارد کنید؛ خالی بگذارید تا توکن فعلی حفظ شود."
                : "توکن فقط برای هدر درخواست‌ها استفاده می‌شود و در این رابط نمایش داده نمی‌شود."
            }
          >
            <Input
              type="password"
              autoComplete="new-password"
              dir="ltr"
              placeholder={modal.edit?.has_token ? "•••••••• (ثبت‌شده)" : ""}
              value={form.token}
              onChange={(e) => setForm({ ...form, token: e.target.value })}
            />
          </Field>
          <Toggle
            checked={form.is_enabled}
            onChange={(v) => setForm({ ...form, is_enabled: v })}
            label="فعال باشد (ارجاع به این ایجنت باز می‌شود)"
          />
        </div>
      </Modal>

      <ConfirmDialog
        open={del !== null}
        onClose={() => setDel(null)}
        onConfirm={async () => {
          if (!del) return;
          try {
            await api.admin.deleteCodingAgent(del.id);
            toast.success("ایجنت حذف شد");
            setDel(null);
            agents.reload();
          } catch (err) {
            toast.error(message(err, "حذف ایجنت ناموفق بود"));
          }
        }}
        danger
        title="حذف ایجنت"
        message={`با حذف «${del?.display_name || del?.agent_key || ""}» دیگر تسکی به آن ارجاع نمی‌شود. مطمئن هستید؟`}
        confirmLabel="حذف کن"
      />
    </>
  );
}
