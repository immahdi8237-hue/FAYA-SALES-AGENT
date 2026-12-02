"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bell, BellOff, CheckCheck, Mail, Send, Settings2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton } from "@/components/Loading";
import { Field, Select } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { api, type NotificationOut, type NotificationPrefs } from "@/lib/api";
import { formatRelative, formatDateTime, faNum } from "@/lib/format";
import {
  NOTIFICATION_TYPE_LABELS,
  URGENCY_LABELS,
  URGENCY_TONES,
} from "@/lib/labels";

const CHANNEL_LABELS: Record<string, string> = {
  inapp: "داخل برنامه",
  email: "ایمیل",
  telegram: "تلگرام",
};

const URGENCY_OPTIONS = ["low", "normal", "high", "critical"].map((v) => ({
  value: v,
  label: URGENCY_LABELS[v] ?? v,
}));

const PAGE_SIZE = 20;

export default function NotificationsPage() {
  return (
    <AppShell title="اعلان‌ها">
      <NotificationsContent />
    </AppShell>
  );
}

function NotificationsContent() {
  const toast = useToast();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(0);

  const list = useApi(
    () =>
      api.notifications.list({
        unread_only: unreadOnly,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }),
    [unreadOnly, page]
  );

  useEffect(() => {
    setPage(0);
  }, [unreadOnly]);

  const markRead = async (n: NotificationOut) => {
    if (n.status === "read") return;
    try {
      await api.notifications.markRead(n.id);
      const cur = list.data;
      if (cur) {
        list.setData({
          ...cur,
          items: cur.items.map((it) => (it.id === n.id ? { ...it, status: "read" } : it)),
        });
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در خوانده‌شدن اعلان");
    }
  };

  const markAll = async () => {
    try {
      const res = await api.notifications.markAllRead();
      toast.success(`همه اعلان‌ها خوانده شدند (${faNum(res.updated ?? 0)} مورد)`);
      list.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در عملیات");
    }
  };

  const items = list.data?.items ?? [];
  const total = list.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <div className="space-y-5 lg:col-span-2">
        <SectionCard
          title="صندوق اعلان‌ها"
          description="رویدادهای مهم سیستم: پاسخ مشتری، ارسال پیشنهاد، قطعی منابع و وظایف فوری."
          actions={
            <>
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={unreadOnly}
                  onChange={(e) => setUnreadOnly(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-primary-600 focus:ring-primary-500 dark:border-slate-600 dark:bg-slate-900"
                />
                فقط خوانده‌نشده‌ها
              </label>
              <button type="button" className="btn btn-secondary btn-sm" onClick={markAll}>
                <CheckCheck size={14} aria-hidden className="ml-1" />
                خواندن همه
              </button>
            </>
          }
        >
          {list.loading ? (
            <CardSkeleton count={4} />
          ) : list.error ? (
            <ErrorState message={list.error} onRetry={list.reload} />
          ) : items.length === 0 ? (
            <EmptyState
              icon={<BellOff size={36} strokeWidth={1.5} aria-hidden />}
              title={unreadOnly ? "اعلان خوانده‌نشده‌ای ندارید" : "اعلانی وجود ندارد"}
              description={
                unreadOnly
                  ? "همه اعلان‌ها خوانده شده‌اند."
                  : "به‌محض وقوع رویدادهای مهم (پاسخ مشتری، ارسال پیشنهاد، قطعی منبع و…) اینجا اطلاع‌رسانی می‌شود."
              }
            />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((n) => {
                const unread = n.status !== "read";
                const inner = (
                  <div
                    className={`flex items-start gap-3 rounded-lg px-3 py-3 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 ${
                      unread ? "bg-primary-50/60 dark:bg-primary-950/20" : ""
                    }`}
                  >
                    <span
                      className={`mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
                        unread ? "bg-primary-500" : "bg-slate-300 dark:bg-slate-700"
                      }`}
                      aria-label={unread ? "خوانده‌نشده" : "خوانده‌شده"}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-bold text-slate-800 dark:text-slate-100">
                          {n.title || NOTIFICATION_TYPE_LABELS[n.type] || n.type}
                        </p>
                        <StatusPill
                          label={URGENCY_LABELS[n.urgency] ?? n.urgency}
                          tone={URGENCY_TONES[n.urgency] ?? "slate"}
                        />
                        <Badge tone="slate" title="کانال">
                          {n.channel === "email" ? (
                            <Mail size={11} aria-hidden className="ml-1" />
                          ) : n.channel === "telegram" ? (
                            <Send size={11} aria-hidden className="ml-1" />
                          ) : (
                            <Bell size={11} aria-hidden className="ml-1" />
                          )}
                          {CHANNEL_LABELS[n.channel] ?? n.channel}
                        </Badge>
                        {NOTIFICATION_TYPE_LABELS[n.type] && (
                          <span className="text-[11px] text-slate-400">
                            {NOTIFICATION_TYPE_LABELS[n.type]}
                          </span>
                        )}
                      </div>
                      {n.body && (
                        <p className="mt-1 text-xs leading-6 text-slate-600 dark:text-slate-300">
                          {n.body}
                        </p>
                      )}
                      <p
                        className="num mt-1 text-[11px] text-slate-400 dark:text-slate-500"
                        title={formatDateTime(n.created_at)}
                      >
                        {formatRelative(n.created_at)}
                        {n.sent_at ? ` — ارسال: ${formatDateTime(n.sent_at)}` : ""}
                      </p>
                    </div>
                    {unread && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm shrink-0"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          void markRead(n);
                        }}
                      >
                        خوانده شد
                      </button>
                    )}
                  </div>
                );
                return (
                  <li key={n.id}>
                    {n.link ? (
                      <Link
                        href={n.link}
                        onClick={() => void markRead(n)}
                        className="block focus-visible:ring-2 focus-visible:ring-primary-500"
                        aria-label={n.title || "اعلان"}
                      >
                        {inner}
                      </Link>
                    ) : (
                      <button
                        type="button"
                        className="block w-full text-right focus-visible:ring-2 focus-visible:ring-primary-500"
                        onClick={() => void markRead(n)}
                      >
                        {inner}
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {!list.loading && !list.error && total > PAGE_SIZE && (
            <nav
              className="mt-4 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400"
              aria-label="صفحه‌بندی اعلان‌ها"
            >
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={page === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                قبلی
              </button>
              <span className="num">
                صفحه {faNum(page + 1)} از {faNum(totalPages)} — مجموع {faNum(total)}
              </span>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                بعدی
              </button>
            </nav>
          )}
        </SectionCard>
      </div>

      <div>
        <PrefsCard />
      </div>
    </div>
  );
}

function PrefsCard() {
  const toast = useToast();
  const prefs = useApi(() => api.notifications.getPrefs(), []);
  const [draft, setDraft] = useState<NotificationPrefs | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (prefs.data && !draft) setDraft(prefs.data);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefs.data]);

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    try {
      await api.notifications.setPrefs(draft);
      toast.success("ترجیحات اعلان ذخیره شد");
      prefs.reload();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در ذخیره ترجیحات");
    } finally {
      setSaving(false);
    }
  };

  const current = draft ?? prefs.data;

  return (
    <SectionCard
      title="ترجیحات اعلان"
      description="حداقل سطح اهمیت برای دریافت اعلان در هر کانال را تعیین کنید."
    >
      {prefs.loading ? (
        <CardSkeleton count={2} />
      ) : prefs.error ? (
        <ErrorState message={prefs.error} onRetry={prefs.reload} />
      ) : !current ? null : (
        <div className="space-y-4">
          <Field
            label="داخل برنامه (زنگوله)"
            hint="همیشه فعال است؛ سطح حداقل اهمیت را انتخاب کنید."
          >
            <Select
              options={URGENCY_OPTIONS}
              value={current.inapp}
              onChange={(e) => setDraft({ ...current, inapp: e.target.value })}
            />
          </Field>
          <Field label="ایمیل">
            <Select
              options={URGENCY_OPTIONS}
              value={current.email}
              onChange={(e) => setDraft({ ...current, email: e.target.value })}
            />
          </Field>
          <Field
            label="تلگرام"
            hint="نیازمند پیکربندی بات تلگرام توسط مدیر سیستم است."
          >
            <Select
              options={URGENCY_OPTIONS}
              value={current.telegram}
              onChange={(e) => setDraft({ ...current, telegram: e.target.value })}
            />
          </Field>
          <div className="flex items-center gap-3 pt-1">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => void save()}
              disabled={saving}
            >
              <Settings2 size={14} aria-hidden className="ml-1" />
              {saving ? "در حال ذخیره…" : "ذخیره ترجیحات"}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setDraft(prefs.data)}
              disabled={saving}
            >
              بازنشانی
            </button>
          </div>
          <p className="text-[11px] leading-5 text-slate-400 dark:text-slate-500">
            اعلان‌هایی با اهمیت کمتر از سطح انتخابی در آن کانال ارسال نمی‌شوند.
          </p>
        </div>
      )}
    </SectionCard>
  );
}
