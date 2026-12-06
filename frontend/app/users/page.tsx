"use client";

import { useState } from "react";
import { Inbox, KeyRound, Pencil, Plus, ShieldAlert, UserCheck, UserX, Users } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { DataTable, type Column } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { LoadingBlock, TableSkeleton } from "@/components/Loading";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { Field, Input, Select, Textarea, Toggle } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, type PendingSignup, type UserOut } from "@/lib/api";
import { faNum, formatDateTime } from "@/lib/format";
import { ROLE_LABELS } from "@/lib/labels";

const ROLE_OPTIONS = Object.entries(ROLE_LABELS).map(([value, label]) => ({ value, label }));

export default function UsersPage() {
  return (
    <AppShell title="کاربران">
      <UsersContent />
    </AppShell>
  );
}

function UsersContent() {
  const { isAdmin, isSalesManager, loading } = useAuth();
  const toast = useToast();
  const users = useApi(() => api.auth.listUsers(), [], { enabled: isAdmin || isSalesManager });

  const [modal, setModal] = useState<{ open: boolean; edit: UserOut | null }>({ open: false, edit: null });
  const [form, setForm] = useState({
    username: "",
    email: "",
    password: "",
    full_name: "",
    role: "employee",
    expertise: "",
    is_active: true,
  });
  const [saving, setSaving] = useState(false);
  const [toggleUser, setToggleUser] = useState<UserOut | null>(null);
  const [toggling, setToggling] = useState(false);

  if (loading) return <LoadingBlock label="در حال بررسی دسترسی…" />;

  if (!isAdmin && !isSalesManager) {
    return (
      <EmptyState
        icon={<ShieldAlert size={36} strokeWidth={1.5} aria-hidden />}
        title="دسترسی ندارید"
        description="مدیریت کاربران فقط برای مدیر سیستم و مدیر فروش در دسترس است."
      />
    );
  }

  const openCreate = () => {
    setForm({ username: "", email: "", password: "", full_name: "", role: "employee", expertise: "", is_active: true });
    setModal({ open: true, edit: null });
  };
  const openEdit = (u: UserOut) => {
    setForm({
      username: u.username ?? "",
      email: u.email ?? "",
      password: "",
      full_name: u.full_name ?? "",
      role: String(u.role ?? "employee"),
      expertise: (u.expertise ?? []).join("، "),
      is_active: u.is_active,
    });
    setModal({ open: true, edit: u });
  };

  const save = async () => {
    const expertise = form.expertise
      .split(/[,،]/)
      .map((x) => x.trim())
      .filter(Boolean);
    setSaving(true);
    try {
      if (modal.edit) {
        await api.auth.updateUser(modal.edit.id, {
          full_name: form.full_name.trim(),
          role: form.role,
          is_active: form.is_active,
          expertise,
          ...(form.password ? { password: form.password } : {}),
        });
        toast.success("کاربر به‌روزرسانی شد");
      } else {
        if (!form.username.trim() || !form.password) {
          toast.error("نام کاربری و رمز عبور الزامی است");
          setSaving(false);
          return;
        }
        await api.auth.createUser({
          username: form.username.trim(),
          email: form.email.trim(),
          password: form.password,
          full_name: form.full_name.trim(),
          role: form.role,
          expertise,
        });
        toast.success("کاربر جدید ایجاد شد");
      }
      setModal({ open: false, edit: null });
      users.reload();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در ذخیره کاربر");
    } finally {
      setSaving(false);
    }
  };

  const doToggleActive = async () => {
    if (!toggleUser) return;
    setToggling(true);
    try {
      await api.auth.updateUser(toggleUser.id, { is_active: !toggleUser.is_active });
      toast.success(toggleUser.is_active ? "کاربر غیرفعال شد" : "کاربر فعال شد");
      setToggleUser(null);
      users.reload();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در تغییر وضعیت کاربر");
    } finally {
      setToggling(false);
    }
  };

  const columns: Column<UserOut>[] = [
    { key: "id", header: "شناسه", render: (u) => <span className="num">#{faNum(u.id)}</span> },
    {
      key: "full_name",
      header: "نام",
      render: (u) => (
        <div>
          <p className="font-medium text-slate-800 dark:text-slate-100">{u.full_name || "—"}</p>
          <p className="num text-[11px] text-slate-400" dir="ltr">@{u.username}</p>
        </div>
      ),
    },
    {
      key: "email",
      header: "ایمیل",
      render: (u) => <span dir="ltr" className="num text-xs text-slate-500 dark:text-slate-400">{u.email || "—"}</span>,
    },
    {
      key: "role",
      header: "نقش",
      render: (u) => <Badge tone={String(u.role) === "admin" ? "indigo" : "sky"}>{ROLE_LABELS[String(u.role)] ?? u.role}</Badge>,
    },
    {
      key: "expertise",
      header: "تخصص‌ها",
      render: (u) =>
        (u.expertise?.length ?? 0) > 0 ? (
          <div className="flex flex-wrap gap-1">
            {(u.expertise ?? []).map((e) => (
              <Badge key={e} tone="slate">{e}</Badge>
            ))}
          </div>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
    {
      key: "is_active",
      header: "وضعیت",
      render: (u) => {
        if (u.signup_status === "pending") return <StatusPill label="در انتظار تأیید" tone="amber" />;
        if (u.signup_status === "rejected") return <StatusPill label="رد شده" tone="rose" />;
        return <StatusPill label={u.is_active ? "فعال" : "غیرفعال"} tone={u.is_active ? "green" : "slate"} />;
      },
    },
    {
      key: "actions",
      header: "عملیات",
      render: (u) => (
        <div className="flex items-center gap-1">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEdit(u)} aria-label={`ویرایش ${u.username}`}>
            <Pencil size={13} aria-hidden />
          </button>
          <button
            type="button"
            className={`btn btn-sm ${u.is_active ? "btn-danger" : "btn-success"}`}
            onClick={() => setToggleUser(u)}
            aria-label={u.is_active ? `غیرفعال‌سازی ${u.username}` : `فعال‌سازی ${u.username}`}
            title={u.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}
          >
            {u.is_active ? <UserX size={13} aria-hidden /> : <UserCheck size={13} aria-hidden />}
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      {isAdmin && <PendingSignups onReviewed={users.reload} />}

      <SectionCard
        title="کاربران سیستم"
        description="اعضای تیم فروش، نقش‌ها و تخصص‌ها. نقش‌ها دسترسی‌ها و صف وظایف هر کاربر را تعیین می‌کنند."
        padded={false}
        actions={
          <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
            <Plus size={14} aria-hidden className="ml-1" />
            کاربر جدید
          </button>
        }
      >
        {users.loading ? (
          <TableSkeleton rows={5} cols={6} />
        ) : users.error ? (
          <div className="p-5">
            <ErrorState message={users.error} onRetry={users.reload} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={users.data ?? []}
            keyOf={(u) => u.id}
            emptyTitle="کاربری یافت نشد"
            emptyDescription="اولین کاربر تیم فروش را ایجاد کنید."
          />
        )}
      </SectionCard>

      <Modal
        open={modal.open}
        onClose={() => setModal({ open: false, edit: null })}
        title={modal.edit ? `ویرایش کاربر: ${modal.edit.username}` : "کاربر جدید"}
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
          <Field label="نام کاربری" required>
            <Input
              dir="ltr"
              value={form.username}
              disabled={modal.edit !== null}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
            />
          </Field>
          <Field label="ایمیل">
            <Input
              type="email"
              dir="ltr"
              className="num"
              value={form.email}
              disabled={modal.edit !== null}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </Field>
          <Field label="نام و نام خانوادگی">
            <Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Field>
          <Field label="نقش" required>
            <Select options={ROLE_OPTIONS} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field
              label={modal.edit ? "بازنشانی رمز عبور" : "رمز عبور"}
              required={!modal.edit}
              hint={modal.edit ? "برای تغییر رمز، مقدار جدید را وارد کنید؛ خالی بگذارید تا رمز فعلی حفظ شود." : undefined}
            >
              <Input
                type="password"
                autoComplete="new-password"
                dir="ltr"
                placeholder={modal.edit ? "•••••••• (بدون تغییر)" : ""}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="تخصص‌ها" hint="با کاما جدا کنید؛ برای ارجاع سرنخ‌های فنی به بازبین مناسب استفاده می‌شود.">
              <Textarea rows={2} value={form.expertise} onChange={(e) => setForm({ ...form, expertise: e.target.value })} />
            </Field>
          </div>
          {modal.edit && (
            <div className="sm:col-span-2">
              <Toggle checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="کاربر فعال باشد" />
            </div>
          )}
          <div className="sm:col-span-2 flex items-center gap-2 text-[11px] text-slate-400 dark:text-slate-500">
            <KeyRound size={13} aria-hidden />
            رمز عبور فقط نوشتنی است و پس از ذخیره هرگز نمایش داده نمی‌شود.
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={toggleUser !== null}
        onClose={() => setToggleUser(null)}
        onConfirm={() => void doToggleActive()}
        busy={toggling}
        danger={toggleUser?.is_active ?? false}
        title={toggleUser?.is_active ? "غیرفعال‌سازی کاربر" : "فعال‌سازی کاربر"}
        message={
          toggleUser?.is_active
            ? `کاربر «${toggleUser.full_name || toggleUser.username}» غیرفعال شود؟ دسترسی او به سیستم قطع می‌شود.`
            : `کاربر «${toggleUser?.full_name || toggleUser?.username || ""}» فعال شود؟`
        }
        confirmLabel={toggleUser?.is_active ? "غیرفعال کن" : "فعال کن"}
      />

      <p className="flex items-center gap-1 text-[11px] text-slate-400 dark:text-slate-500">
        <Users size={12} aria-hidden />
        نقش‌ها: مدیر سیستم (دسترسی کامل)، مدیر فروش (تأیید و تخصیص)، کارشناس فروش (پیگیری سرنخ‌ها)، بازبین فنی (بازبینی فنی)، فقط مشاهده.
      </p>
    </>
  );
}

function PendingSignups({ onReviewed }: { onReviewed: () => void }) {
  const toast = useToast();
  const pending = useApi(() => api.auth.listPendingSignups(), []);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reject, setReject] = useState<PendingSignup | null>(null);
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);

  const approve = async (u: PendingSignup) => {
    setBusyId(u.id);
    try {
      await api.auth.approveSignup(u.id);
      toast.success(`حساب «${u.full_name || u.username}» تأیید و فعال شد`);
      pending.reload();
      onReviewed();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در تأیید درخواست");
    } finally {
      setBusyId(null);
    }
  };

  const doReject = async () => {
    if (!reject) return;
    setRejecting(true);
    try {
      await api.auth.rejectSignup(reject.id, reason.trim());
      toast.success(`درخواست «${reject.full_name || reject.username}» رد شد`);
      setReject(null);
      setReason("");
      pending.reload();
      onReviewed();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در رد درخواست");
    } finally {
      setRejecting(false);
    }
  };

  const rows = pending.data ?? [];

  return (
    <SectionCard
      title="درخواست‌های ثبت‌نام در انتظار تأیید"
      description="حساب‌های ثبت‌نام‌شده به‌صورت خودکار تا تأیید مدیر غیرفعال می‌مانند. با «تأیید» دسترسی کاربر فعال می‌شود."
      actions={rows.length > 0 ? <Badge tone="amber">{faNum(rows.length)} در انتظار</Badge> : undefined}
      padded={false}
    >
      {pending.loading ? (
        <TableSkeleton rows={2} cols={4} />
      ) : pending.error ? (
        <div className="p-5">
          <ErrorState message={pending.error} onRetry={pending.reload} />
        </div>
      ) : rows.length === 0 ? (
        <div className="p-5">
          <EmptyState
            icon={<Inbox size={32} strokeWidth={1.5} aria-hidden />}
            title="درخواستی در انتظار نیست"
            description="همهٔ ثبت‌نام‌های خودکار بررسی شده‌اند."
          />
        </div>
      ) : (
        <ul className="divide-y divide-slate-100 dark:divide-slate-800/60">
          {rows.map((u) => (
            <li key={u.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="truncate font-medium text-slate-800 dark:text-slate-100">
                  {u.full_name || "—"}
                  <span className="num mr-2 text-[11px] text-slate-400" dir="ltr">@{u.username}</span>
                </p>
                <p className="num truncate text-xs text-slate-500 dark:text-slate-400" dir="ltr">{u.email}</p>
                {u.created_at && (
                  <p className="num mt-0.5 text-[11px] text-slate-400">{formatDateTime(u.created_at)}</p>
                )}
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  className="btn btn-success btn-sm"
                  onClick={() => void approve(u)}
                  disabled={busyId === u.id}
                  aria-label={`تأیید ${u.username}`}
                >
                  <UserCheck size={13} aria-hidden />
                  تأیید
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() => { setReject(u); setReason(""); }}
                  disabled={busyId === u.id}
                  aria-label={`رد ${u.username}`}
                >
                  <UserX size={13} aria-hidden />
                  رد
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <Modal
        open={reject !== null}
        onClose={() => setReject(null)}
        title={reject ? `رد درخواست: ${reject.full_name || reject.username}` : "رد درخواست"}
        footer={
          <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setReject(null)}>
              انصراف
            </button>
            <button type="button" className="btn btn-danger btn-sm" onClick={() => void doReject()} disabled={rejecting}>
              {rejecting ? "در حال رد…" : "رد درخواست"}
            </button>
          </>
        }
      >
        <Field label="دلیل رد (اختیاری)" hint="این دلیل برای کاربر در اعلان نمایش داده می‌شود.">
          <Textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="مثلاً: هنوز موقعیت شغلی‌ای برای این نقش نداریم." />
        </Field>
        <p className="mt-3 text-[11px] text-slate-400 dark:text-slate-500">
          با رد، حساب غیرفعال می‌ماند و کاربر اعلان رد را دریافت می‌کند. دادهٔ او حذف نمی‌شود و بعداً قابل تأیید است.
        </p>
      </Modal>
    </SectionCard>
  );
}
