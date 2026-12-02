"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Cable,
  FlaskConical,
  KeyRound,
  PlugZap,
  RefreshCw,
  ShieldCheck,
  UserPlus,
  XOctagon,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { Field, Input, Select, Textarea, Toggle } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, ApiError, type AccountOut, type SourceOut } from "@/lib/api";
import { faNum, formatDate, formatDateTime } from "@/lib/format";
import {
  ACCEPTANCE_STATUS_LABELS,
  ACCEPTANCE_STATUS_TONES,
  ACCOUNT_STATUS_LABELS,
  ACCOUNT_STATUS_TONES,
  AUTH_METHOD_LABELS,
  CAPABILITY_LABELS,
  INTEGRATION_KIND_LABELS,
  SOURCE_STATUS_LABELS,
  SOURCE_STATUS_TONES,
} from "@/lib/labels";

export default function SourcesPage() {
  return (
    <AppShell title="منابع کشف فرصت">
      <SourcesContent />
    </AppShell>
  );
}

const STATUS_LIFECYCLE = [
  "implemented",
  "configured",
  "authenticated",
  "tested",
  "operational",
] as const;

function SourcesContent() {
  const { isAdmin, isSalesManager, canWriteOpportunities } = useAuth();
  const { toast } = useToast();
  const sources = useApi(() => api.sources.list(), []);
  const [busy, setBusy] = useState<string | null>(null);
  const [acceptanceFor, setAcceptanceFor] = useState<SourceOut | null>(null);
  const [accountFor, setAccountFor] = useState<SourceOut | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<AccountOut | null>(null);
  const [manualLeadOpen, setManualLeadOpen] = useState(false);
  const [manualLeadSource, setManualLeadSource] = useState("linkedin");

  async function act(
    key: string,
    fn: () => Promise<unknown>,
    success: (r: unknown) => string | { message: string; kind?: "success" | "error" | "info" },
  ) {
    setBusy(key);
    try {
      const res = await fn();
      const out = success(res);
      if (typeof out === "string") toast(out, "success");
      else toast(out.message, out.kind ?? "success");
      sources.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "عملیات ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  async function runTest(s: SourceOut) {
    setBusy(`test-${s.id}`);
    try {
      const res = await api.sources.test(s.id);
      if (res.ok) toast("آزمون اتصال موفق بود", "success");
      else toast(`آزمون اتصال ناموفق: ${res.error ?? "خطای نامشخص"}`, "error");
      sources.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "آزمون اتصال ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  async function runAcceptance(s: SourceOut) {
    setBusy(`acc-${s.id}`);
    try {
      const report = await api.sources.runAcceptance(s.id);
      const passed = (report.gates ?? []).filter((g) => g.status === "passed").length;
      const total = (report.gates ?? []).length;
      toast(
        `پذیرش اجرا شد: ${faNum(passed)} از ${faNum(total)} گام موفق${report.result ? ` — نتیجه: ${report.result}` : ""}`,
        passed === total && total > 0 ? "success" : "info"
      );
      sources.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "اجرای پذیرش ناموفق بود", "error");
    } finally {
      setBusy(null);
    }
  }

  if (sources.loading) return <CardSkeleton count={6} />;
  if (sources.error) return <ErrorState message={sources.error} onRetry={sources.reload} />;

  const items = sources.data ?? [];

  return (
    <div className="space-y-5">
      <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
        <p className="text-xs leading-6 text-slate-500 dark:text-slate-400">
          <ShieldCheck size={15} className="ml-1 inline text-emerald-500" aria-hidden />
          <strong className="text-slate-700 dark:text-slate-200">امنیت اطلاعات:</strong>{" "}
          همه اطلاعات احراز هویت (کلید API، رمز عبور، نشست مرورگر) به‌صورت رمزنگاری‌شده ذخیره می‌شوند و
          هرگز توسط API بازگردانده نمی‌شوند؛ فقط وضعیت و یک راهنمای ماسک‌شده نمایش داده می‌شود.
        </p>
        <button
          type="button"
          className="btn-secondary btn-sm"
          onClick={() => {
            setManualLeadSource("linkedin");
            setManualLeadOpen(true);
          }}
          disabled={!canWriteOpportunities}
        >
          <UserPlus size={14} aria-hidden />
          ثبت سرنخ دستی (لینکدین)
        </button>
      </div>

      {!items.length ? (
        <EmptyState
          title="منبعی ثبت نشده است"
          description="پس از راه‌اندازی بک‌اند، منابع به‌صورت خودکار seed می‌شوند."
          icon={<Cable size={40} strokeWidth={1.25} aria-hidden />}
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
          {items.map((s) => (
            <SourceCard
              key={s.id}
              source={s}
              busy={busy}
              isAdmin={isAdmin}
              canTest={isSalesManager}
              canSync={canWriteOpportunities}
              onToggle={(enabled) =>
                act(`en-${s.id}`, () => api.sources.update(s.id, { is_enabled: enabled }), () =>
                  enabled ? "منبع فعال شد" : "منبع غیرفعال شد"
                )
              }
              onTest={() => runTest(s)}
              onAcceptance={() => runAcceptance(s)}
              onShowAcceptance={() => setAcceptanceFor(s)}
              onAddAccount={() => setAccountFor(s)}
              onVerify={(a) =>
                act(`verify-${a.id}`, () => api.sources.verifyAccount(a.id), (r) => {
                  const res = r as { ok: boolean; error?: string };
                  return res.ok
                    ? "حساب با موفقیت احراز هویت و فعال شد"
                    : `احراز هویت ناموفق: ${res.error ?? "خطای نامشخص"}`;
                })
              }
              onSync={() =>
                act(`sync-${s.id}`, () => api.sources.sync(s.id), (r) => {
                  const sum = r as { collected: number; duplicates: number; unmatched: number; errors: string[] };
                  const errs = sum.errors ?? [];
                  const base = `${faNum(sum.collected ?? 0)} فرصت جدید، ${faNum(sum.duplicates ?? 0)} تکراری، ${faNum(sum.unmatched ?? 0)} بدون انطباق`;
                  if (errs.length) {
                    return {
                      message: `همگام‌سازی با خطا پایان یافت — ${base}؛ ${faNum(errs.length)} خطا: ${errs[0]}`,
                      kind: "error",
                    };
                  }
                  if ((sum.collected ?? 0) === 0 && (sum.duplicates ?? 0) === 0 && (sum.unmatched ?? 0) === 0) {
                    return { message: `همگام‌سازی انجام شد ولی رکورد جدیدی یافت نشد — ${base}`, kind: "info" };
                  }
                  return { message: `همگام‌سازی با موفقیت انجام شد — ${base}`, kind: "success" };
                })
              }
              onRevoke={(a) => setRevokeTarget(a)}
              onManualLead={() => {
                setManualLeadSource(s.key);
                setManualLeadOpen(true);
              }}
            />
          ))}
        </div>
      )}

      {acceptanceFor && (
        <AcceptanceModal source={acceptanceFor} onClose={() => setAcceptanceFor(null)} />
      )}
      {accountFor && (
        <AccountModal source={accountFor} onClose={() => setAccountFor(null)} />
      )}
      <ConfirmDialog
        open={revokeTarget !== null}
        onClose={() => setRevokeTarget(null)}
        title="لغو اتصال حساب"
        message="با لغو اتصال، اطلاعات رمزنگاری‌شده این حساب برای همیشه حذف می‌شود و اتصال مجدداً قابل استفاده نیست. ادامه می‌دهید؟"
        confirmLabel="بله، لغو اتصال"
        danger
        busy={busy === "revoke"}
        onConfirm={() => {
          if (!revokeTarget) return;
          act("revoke", () => api.sources.revokeAccount(revokeTarget.id), () => "اتصال حساب لغو شد").then(() =>
            setRevokeTarget(null)
          );
        }}
      />
      <ManualLeadModal
        open={manualLeadOpen}
        defaultSourceKey={manualLeadSource}
        sourceKeys={items.map((s) => s.key)}
        onClose={() => setManualLeadOpen(false)}
      />
    </div>
  );
}

function SourceCard({
  source: s,
  busy,
  isAdmin,
  canTest,
  canSync,
  onToggle,
  onTest,
  onAcceptance,
  onShowAcceptance,
  onAddAccount,
  onVerify,
  onSync,
  onRevoke,
  onManualLead,
}: {
  source: SourceOut;
  busy: string | null;
  isAdmin: boolean;
  canTest: boolean;
  canSync: boolean;
  onToggle: (enabled: boolean) => void;
  onTest: () => void;
  onAcceptance: () => void;
  onShowAcceptance: () => void;
  onAddAccount: () => void;
  onVerify: (a: AccountOut) => void;
  onSync: () => void;
  onRevoke: (a: AccountOut) => void;
  onManualLead: () => void;
}) {
  const statusIdx = STATUS_LIFECYCLE.indexOf(s.status as (typeof STATUS_LIFECYCLE)[number]);
  return (
    <article className="card flex flex-col p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-extrabold text-slate-800 dark:text-slate-100">
            {s.name_fa || s.name}
            <span className="num mr-2 text-[11px] font-normal text-slate-400">({s.key})</span>
          </h3>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusPill
              label={SOURCE_STATUS_LABELS[s.status] ?? s.status}
              tone={SOURCE_STATUS_TONES[s.status] ?? "slate"}
            />
            <Badge tone="slate">{INTEGRATION_KIND_LABELS[s.integration_kind] ?? s.integration_kind}</Badge>
            {s.is_enabled ? <Badge tone="green">فعال</Badge> : <Badge tone="slate">غیرفعال</Badge>}
          </div>
        </div>
        <div className="flex flex-col items-end gap-2">
          <Toggle
            checked={s.is_enabled}
            onChange={onToggle}
            disabled={!isAdmin}
            label="فعال‌سازی"
          />
          {!isAdmin && <span className="text-[10px] text-slate-400">فقط ادمین</span>}
        </div>
      </header>

      {/* چرخه عمر وضعیت */}
      <div className="mt-4">
        <p className="mb-1.5 text-[11px] font-bold text-slate-500 dark:text-slate-400">
          چرخه عمر وضعیت (صادقانه — فقط بر اساس شواهد واقعی):
        </p>
        <ol className="flex flex-wrap items-center gap-1" aria-label="چرخه عمر وضعیت منبع">
          {STATUS_LIFECYCLE.map((st, i) => {
            const reached = statusIdx >= i;
            return (
              <li key={st} className="flex items-center gap-1">
                {i > 0 && <span className="text-slate-300 dark:text-slate-600" aria-hidden>←</span>}
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                    reached
                      ? "bg-primary-100 text-primary-700 dark:bg-primary-900/40 dark:text-primary-300"
                      : "bg-slate-100 text-slate-400 dark:bg-slate-800 dark:text-slate-500"
                  }`}
                >
                  {SOURCE_STATUS_LABELS[st]}
                </span>
              </li>
            );
          })}
          {["awaiting_credentials", "error"].includes(s.status) && (
            <li>
              <Badge tone={s.status === "error" ? "red" : "orange"}>
                <XOctagon size={11} aria-hidden />
                {SOURCE_STATUS_LABELS[s.status]}
              </Badge>
            </li>
          )}
        </ol>
      </div>

      {/* قابلیت‌ها */}
      <div className="mt-4 grid grid-cols-1 gap-3 text-[11px] md:grid-cols-2">
        <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/50">
          <p className="mb-1.5 font-bold text-slate-500 dark:text-slate-400">قابلیت‌های اعلام‌شده</p>
          <div className="flex flex-wrap gap-1">
            {Object.keys(s.capabilities ?? {}).length === 0 && <span className="text-slate-400">—</span>}
            {Object.entries(s.capabilities ?? {}).map(([k, v]) => (
              <Badge key={k} tone={v ? "sky" : "slate"}>
                {CAPABILITY_LABELS[k] ?? k}: {v ? "بله" : "خیر"}
              </Badge>
            ))}
          </div>
        </div>
        <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-800/50">
          <p className="mb-1.5 font-bold text-emerald-600 dark:text-emerald-400">
            قابلیت‌های تأییدشده (پس از آزمون موفق)
          </p>
          <div className="flex flex-wrap gap-1">
            {Object.keys(s.verified_capabilities ?? {}).length === 0 && (
              <span className="text-slate-400">هنوز هیچ قابلیتی تأیید نشده است</span>
            )}
            {Object.entries(s.verified_capabilities ?? {}).map(([k, v]) => (
              <Badge key={k} tone={v ? "green" : "slate"}>
                {CAPABILITY_LABELS[k] ?? k}: {v ? "تأیید شد" : "خیر"}
              </Badge>
            ))}
          </div>
        </div>
      </div>

      {/* همگام‌سازی و خطا */}
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500 dark:text-slate-400">
        <span>آخرین همگام‌سازی: {s.last_sync_at ? formatDateTime(s.last_sync_at) : "هرگز"}</span>
        {s.schedule_minutes != null && <span className="num">بازه: هر {faNum(s.schedule_minutes)} دقیقه</span>}
        {s.base_url && (
          <a href={s.base_url} target="_blank" rel="noopener noreferrer" className="link">
            وب‌سایت منبع
          </a>
        )}
      </div>
      {s.last_error && (
        <p className="mt-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[11px] leading-5 text-rose-700 dark:border-rose-900/50 dark:bg-rose-950/30 dark:text-rose-300">
          آخرین خطا: {s.last_error}
        </p>
      )}
      {s.compliance_notes && (
        <p className="mt-2 text-[11px] leading-5 text-slate-400">{s.compliance_notes}</p>
      )}

      {/* حساب‌ها */}
      <div className="mt-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[11px] font-bold text-slate-500 dark:text-slate-400">حساب‌های متصل</p>
          {isAdmin && (
            <button type="button" className="link text-[11px]" onClick={onAddAccount}>
              <KeyRound size={11} className="inline" aria-hidden /> اتصال حساب جدید
            </button>
          )}
        </div>
        {!s.accounts?.length ? (
          <p className="rounded-lg border border-dashed border-slate-300 px-3 py-2 text-[11px] text-slate-400 dark:border-slate-700">
            حسابی متصل نشده است — برای منابع نیازمند احراز هویت، ابتدا یک حساب اضافه کنید.
          </p>
        ) : (
          <ul className="space-y-2">
            {s.accounts.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-[11px] dark:border-slate-800">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-bold text-slate-700 dark:text-slate-200">
                    {a.label || a.account_ref || `حساب #${faNum(a.id)}`}
                  </span>
                  <Badge tone="slate">{AUTH_METHOD_LABELS[a.auth_method] ?? a.auth_method}</Badge>
                  <StatusPill
                    label={ACCOUNT_STATUS_LABELS[a.status] ?? a.status}
                    tone={ACCOUNT_STATUS_TONES[a.status] ?? "slate"}
                  />
                  {a.last_checked_at && (
                    <span className="text-slate-400">بررسی: {formatDate(a.last_checked_at)}</span>
                  )}
                </span>
                <span className="flex items-center gap-1.5">
                  {isAdmin && a.status !== "revoked" && (
                    <>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        disabled={busy === `verify-${a.id}`}
                        onClick={() => onVerify(a)}
                      >
                        <ShieldCheck size={13} aria-hidden />
                        {busy === `verify-${a.id}` ? "در حال احراز…" : "احراز هویت"}
                      </button>
                      <button
                        type="button"
                        className="btn-secondary btn-sm text-rose-600 dark:text-rose-400"
                        disabled={busy === "revoke"}
                        onClick={() => onRevoke(a)}
                      >
                        لغو اتصال
                      </button>
                    </>
                  )}
                </span>
                {a.last_error && (
                  <span className="w-full text-rose-600 dark:text-rose-400">{a.last_error}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* اقدامات */}
      <footer className="mt-4 flex flex-wrap gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
        <button
          type="button"
          className="btn-secondary btn-sm"
          disabled={!canTest || busy === `test-${s.id}`}
          onClick={onTest}
        >
          <PlugZap size={14} aria-hidden />
          {busy === `test-${s.id}` ? "در حال آزمون…" : "آزمون اتصال"}
        </button>
        {isAdmin && (
          <button
            type="button"
            className="btn-secondary btn-sm"
            disabled={busy === `acc-${s.id}`}
            onClick={onAcceptance}
          >
            <FlaskConical size={14} aria-hidden />
            {busy === `acc-${s.id}` ? "در حال پذیرش…" : "اجرای آزمون پذیرش"}
          </button>
        )}
        <button type="button" className="btn-secondary btn-sm" onClick={onShowAcceptance}>
          <ShieldCheck size={14} aria-hidden />
          گزارش پذیرش
        </button>
        <button
          type="button"
          className="btn-primary btn-sm"
          disabled={!canSync || busy === `sync-${s.id}`}
          onClick={onSync}
        >
          <RefreshCw size={14} aria-hidden />
          {busy === `sync-${s.id}` ? "در حال همگام‌سازی…" : "همگام‌سازی فوری"}
        </button>
        {s.integration_kind === "manual_only" && (
          <button type="button" className="btn-secondary btn-sm" onClick={onManualLead} disabled={!canSync}>
            <UserPlus size={14} aria-hidden />
            ثبت سرنخ دستی
          </button>
        )}
      </footer>
    </article>
  );
}

function AcceptanceModal({ source, onClose }: { source: SourceOut; onClose: () => void }) {
  const records = useApi(() => api.sources.acceptance(source.id), [source.id]);
  return (
    <Modal open onClose={onClose} title={`گزارش پذیرش — ${source.name_fa || source.name}`} wide>
      {records.loading ? (
        <CardSkeleton count={2} />
      ) : records.error ? (
        <ErrorState message={records.error} onRetry={records.reload} />
      ) : !records.data?.length ? (
        <EmptyState
          title="هنوز آزمونی ثبت نشده است"
          description="با «اجرای آزمون پذیرش» یا «آزمون اتصال» شواهد واقعی ثبت می‌شود."
        />
      ) : (
        <table className="w-full text-right text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th scope="col" className="px-2 py-2 font-medium">قابلیت</th>
              <th scope="col" className="px-2 py-2 font-medium">وضعیت</th>
              <th scope="col" className="px-2 py-2 font-medium">زمان آزمون</th>
              <th scope="col" className="px-2 py-2 font-medium">یادداشت / شواهد</th>
            </tr>
          </thead>
          <tbody>
            {records.data.map((r) => (
              <tr key={r.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                <td className="px-2 py-2 font-medium text-slate-700 dark:text-slate-200">
                  {CAPABILITY_LABELS[r.capability] ?? r.capability}
                </td>
                <td className="px-2 py-2">
                  <StatusPill
                    label={ACCEPTANCE_STATUS_LABELS[r.status] ?? r.status}
                    tone={ACCEPTANCE_STATUS_TONES[r.status] ?? "slate"}
                  />
                </td>
                <td className="px-2 py-2 text-slate-500 dark:text-slate-400">{formatDateTime(r.tested_at)}</td>
                <td className="max-w-xs px-2 py-2">
                  <span className="line-clamp-2 text-[11px] text-slate-500 dark:text-slate-400">
                    {r.notes || JSON.stringify(r.evidence ?? {}).slice(0, 120)}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Modal>
  );
}

const AUTH_METHOD_FIELDS: Record<string, Array<{ key: string; label: string; type: string; placeholder: string }>> = {
  api_key: [{ key: "api_key", label: "کلید API", type: "password", placeholder: "کلید API را وارد کنید" }],
  access_token: [{ key: "access_token", label: "توکن دسترسی", type: "password", placeholder: "توکن دسترسی" }],
  username_password: [
    { key: "username", label: "نام کاربری", type: "text", placeholder: "نام کاربری یا شماره" },
    { key: "password", label: "رمز عبور", type: "password", placeholder: "رمز عبور" },
  ],
  browser_session: [
    { key: "storage_state", label: "وضعیت نشست مرورگر (JSON)", type: "textarea", placeholder: "خروجی storageState پلی‌رایت (JSON)" },
  ],
  oauth: [
    { key: "client_id", label: "شناسه کاربر (client_id)", type: "text", placeholder: "client_id" },
    { key: "client_secret", label: "رمز کاربر (client_secret)", type: "password", placeholder: "client_secret" },
    { key: "access_token", label: "توکن دسترسی (اختیاری)", type: "password", placeholder: "access_token" },
  ],
};

function AccountModal({ source, onClose }: { source: SourceOut; onClose: () => void }) {
  const { toast } = useToast();
  const [label, setLabel] = useState("");
  const [authMethod, setAuthMethod] = useState(source.accounts?.length ? "browser_session" : "api_key");
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const fields = AUTH_METHOD_FIELDS[authMethod] ?? AUTH_METHOD_FIELDS.api_key;

  async function submit() {
    const credentials: Record<string, string> = {};
    for (const f of fields) {
      const v = (values[f.key] ?? "").trim();
      if (v) credentials[f.key] = v;
    }
    if (Object.keys(credentials).length === 0) {
      toast("حداقل یک فیلد اعتبارنامه را پر کنید", "error");
      return;
    }
    setBusy(true);
    try {
      await api.sources.createAccount(source.id, { label, auth_method: authMethod, credentials });
      toast("حساب اضافه شد؛ اکنون آن را «احراز هویت» کنید تا فعال شود", "success");
      onClose();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "افزودن حساب ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`اتصال حساب جدید — ${source.name_fa || source.name}`}
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            انصراف
          </button>
          <button type="button" className="btn-primary" onClick={submit} disabled={busy}>
            {busy ? "در حال ثبت…" : "ذخیره رمزنگاری‌شده حساب"}
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-[11px] leading-5 text-emerald-700 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-300">
          اعتبارنامه‌ها پیش از ذخیره‌سازی رمزنگاری (Fernet) می‌شوند و هرگز در پاسخ API یا لاگ‌ها
          بازگردانده نمی‌شوند.
        </p>
        <Field label="برچسب حساب (اختیاری)">
          <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="مثلاً: حساب شرکتی پونیشا" />
        </Field>
        <Field label="روش احراز هویت">
          <Select
            value={authMethod}
            onChange={(e) => {
              setAuthMethod(e.target.value);
              setValues({});
            }}
            options={Object.entries(AUTH_METHOD_LABELS).map(([value, lbl]) => ({ value, label: lbl }))}
          />
        </Field>
        {fields.map((f) => (
          <Field key={f.key} label={f.label}>
            {f.type === "textarea" ? (
              <Textarea
                dir="ltr"
                rows={5}
                className="text-left"
                value={values[f.key] ?? ""}
                onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
                placeholder={f.placeholder}
              />
            ) : (
              <Input
                dir="ltr"
                className="text-left"
                type={f.type}
                autoComplete="off"
                value={values[f.key] ?? ""}
                onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
                placeholder={f.placeholder}
              />
            )}
          </Field>
        ))}
      </div>
    </Modal>
  );
}

function ManualLeadModal({
  open,
  defaultSourceKey,
  sourceKeys,
  onClose,
}: {
  open: boolean;
  defaultSourceKey: string;
  sourceKeys: string[];
  onClose: () => void;
}) {
  const { toast } = useToast();
  const router = useRouter();
  const [form, setForm] = useState({ url: "", title: "", description: "", customer_name: "", source_key: defaultSourceKey });
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  async function submit() {
    if (!form.url.trim() || !form.title.trim() || !form.description.trim()) {
      toast("آدرس، عنوان و توضیحات الزامی هستند", "error");
      return;
    }
    setBusy(true);
    try {
      const res = await api.sources.manualLead({
        url: form.url.trim(),
        title: form.title.trim(),
        description: form.description.trim(),
        customer_name: form.customer_name.trim(),
        source_key: form.source_key || "linkedin",
      });
      toast(
        res.opportunity_id
          ? "سرنخ دستی ثبت و وارد چرخه تحلیل شد"
          : `سرنخ ثبت شد — نتیجه: ${res.outcome}`,
        "success"
      );
      onClose();
      if (res.opportunity_id) router.push(`/opportunities/${res.opportunity_id}`);
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ثبت سرنخ دستی ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="ثبت سرنخ دستی"
      wide
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            انصراف
          </button>
          <button type="button" className="btn-primary" onClick={submit} disabled={busy}>
            {busy ? "در حال ثبت…" : "ثبت سرنخ"}
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <p className="text-[11px] leading-5 text-slate-500 dark:text-slate-400">
          برای منابع «فقط دستی» مانند لینکدین: آگهی یا درخواست پروژه را که خودتان پیدا کرده‌اید
          ثبت کنید تا وارد چرخه تحلیل، امتیازدهی و پیشنهاد شود.
        </p>
        <Field label="منبع" required>
          <Select
            value={form.source_key}
            onChange={(e) => setForm((f) => ({ ...f, source_key: e.target.value }))}
            options={Array.from(new Set(["linkedin", ...sourceKeys])).map((k) => ({ value: k, label: k }))}
          />
        </Field>
        <Field label="آدرس (URL)" required>
          <Input
            dir="ltr"
            className="text-left"
            value={form.url}
            onChange={(e) => setForm((f) => ({ ...f, url: e.target.value }))}
            placeholder="https://www.linkedin.com/..."
          />
        </Field>
        <Field label="عنوان" required>
          <Input value={form.title} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} />
        </Field>
        <Field label="نام کارفرما (اختیاری)">
          <Input value={form.customer_name} onChange={(e) => setForm((f) => ({ ...f, customer_name: e.target.value }))} />
        </Field>
        <Field label="توضیحات کامل آگهی" required>
          <Textarea rows={6} value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
        </Field>
      </div>
    </Modal>
  );
}
