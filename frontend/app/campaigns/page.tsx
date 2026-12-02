"use client";

import { useState } from "react";
import { Pencil, Plus, Search, Trash2, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { Badge, StatusPill } from "@/components/Badge";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton } from "@/components/Loading";
import { EmptyState } from "@/components/EmptyState";
import { Modal, ConfirmDialog } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { Field, Input, Toggle } from "@/components/Field";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { api, ApiError, type ProfileIn, type SearchProfileOut } from "@/lib/api";
import { faNum } from "@/lib/format";
import { SERVICE_CATEGORY_LABELS } from "@/lib/labels";

export default function CampaignsPage() {
  return (
    <AppShell title="کمپین‌های جستجو">
      <CampaignsContent />
    </AppShell>
  );
}

function CampaignsContent() {
  const { isSalesManager, isAdmin } = useAuth();
  const { toast } = useToast();
  const profiles = useApi(() => api.campaigns.list(), []);
  const sources = useApi(() => api.sources.list(), []);
  const [editing, setEditing] = useState<SearchProfileOut | "new" | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<SearchProfileOut | null>(null);
  const [busy, setBusy] = useState(false);

  async function toggleActive(p: SearchProfileOut) {
    setBusy(true);
    try {
      await api.campaigns.update(p.id, profileToInput({ ...p, is_active: !p.is_active }));
      toast(p.is_active ? "پروفایل غیرفعال شد" : "پروفایل فعال شد", "success");
      profiles.reload();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "تغییر وضعیت ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  if (profiles.loading) return <CardSkeleton count={4} />;
  if (profiles.error) return <ErrorState message={profiles.error} onRetry={profiles.reload} />;

  const items = profiles.data ?? [];

  return (
    <div className="space-y-5">
      <SectionCard
        title="پروفایل‌های جستجوی فرصت"
        description="کلیدواژه‌ها (شامل/استثنا/مترادف)، دامنه منابع و اولویت کشف فرصت‌ها را تعیین می‌کنند."
        actions={
          isSalesManager ? (
            <button type="button" className="btn-primary btn-sm" onClick={() => setEditing("new")}>
              <Plus size={14} aria-hidden />
              پروفایل جدید
            </button>
          ) : undefined
        }
      >
        {!items.length ? (
          <EmptyState
            title="پروفایل جستجویی تعریف نشده است"
            description="یک پروفایل با کلیدواژه‌های خدمات خود بسازید تا کشف فرصت آغاز شود."
            icon={<Search size={40} strokeWidth={1.25} aria-hidden />}
          />
        ) : (
          <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {items.map((p) => (
              <li key={p.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">{p.name}</h3>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <span className="num">#{faNum(p.id)}</span>
                      {p.service_category && (
                        <Badge tone="indigo">
                          {SERVICE_CATEGORY_LABELS[p.service_category] ?? p.service_category}
                        </Badge>
                      )}
                      <span className="num">اولویت: {faNum(p.priority)}</span>
                      <StatusPill label={p.semantic_enabled ? "جستجوی معنایی فعال" : "فقط کلیدواژه"} tone={p.semantic_enabled ? "sky" : "slate"} />
                      {p.exact_match_only && <Badge tone="amber">تطابق دقیق</Badge>}
                      {p.min_budget != null && (
                        <span className="num">حداقل بودجه: {faNum(p.min_budget)}</span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Toggle
                      checked={p.is_active}
                      onChange={() => toggleActive(p)}
                      disabled={!isSalesManager || busy}
                      label={p.is_active ? "فعال" : "غیرفعال"}
                    />
                  </div>
                </div>

                <div className="mt-3 space-y-2 text-[11px]">
                  <KeywordRow label="شامل" tone="green" items={p.include_keywords} />
                  <KeywordRow label="استثنا" tone="red" items={p.exclude_keywords} />
                  <KeywordRow label="مترادف" tone="sky" items={p.synonyms} />
                  <KeywordRow label="منابع" tone="violet" items={p.source_keys?.length ? p.source_keys : ["همه منابع فعال"]} />
                  {!!p.languages?.length && <KeywordRow label="زبان‌ها" tone="slate" items={p.languages} />}
                  {!!p.industries?.length && <KeywordRow label="صنایع" tone="slate" items={p.industries} />}
                  {!!p.project_types?.length && <KeywordRow label="انواع پروژه" tone="slate" items={p.project_types} />}
                </div>

                {(isSalesManager || isAdmin) && (
                  <div className="mt-3 flex justify-end gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                    {isSalesManager && (
                      <button type="button" className="btn-secondary btn-sm" onClick={() => setEditing(p)}>
                        <Pencil size={13} aria-hidden />
                        ویرایش
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        type="button"
                        className="btn-secondary btn-sm text-rose-600 dark:text-rose-400"
                        onClick={() => setDeleteTarget(p)}
                      >
                        <Trash2 size={13} aria-hidden />
                        حذف
                      </button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>

      {editing !== null && (
        <ProfileModal
          profile={editing === "new" ? null : editing}
          sourceKeys={(sources.data ?? []).map((s) => s.key)}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            profiles.reload();
          }}
        />
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        title="حذف پروفایل جستجو"
        message={`پروفایل «${deleteTarget?.name ?? ""}» و همه کلیدواژه‌هایش برای همیشه حذف می‌شوند. ادامه می‌دهید؟`}
        confirmLabel="حذف کن"
        danger
        busy={busy}
        onConfirm={async () => {
          if (!deleteTarget) return;
          setBusy(true);
          try {
            await api.campaigns.remove(deleteTarget.id);
            toast("پروفایل حذف شد", "success");
            setDeleteTarget(null);
            profiles.reload();
          } catch (err) {
            toast(err instanceof ApiError ? err.detail : "حذف ناموفق بود", "error");
          } finally {
            setBusy(false);
          }
        }}
      />
    </div>
  );
}

function KeywordRow({
  label,
  items,
  tone,
}: {
  label: string;
  items: string[] | undefined;
  tone: "green" | "red" | "sky" | "violet" | "slate";
}) {
  if (!items?.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="font-bold text-slate-500 dark:text-slate-400">{label}:</span>
      {items.map((it, i) => (
        <Badge key={i} tone={tone}>
          {it}
        </Badge>
      ))}
    </div>
  );
}

function profileToInput(p: SearchProfileOut): ProfileIn {
  return {
    name: p.name,
    service_category: p.service_category,
    is_active: p.is_active,
    priority: p.priority,
    semantic_enabled: p.semantic_enabled,
    exact_match_only: p.exact_match_only,
    languages: p.languages,
    industries: p.industries,
    source_keys: p.source_keys,
    min_budget: p.min_budget,
    project_types: p.project_types,
    include_keywords: p.include_keywords,
    exclude_keywords: p.exclude_keywords,
    synonyms: p.synonyms,
  };
}

function ProfileModal({
  profile,
  sourceKeys,
  onClose,
  onSaved,
}: {
  profile: SearchProfileOut | null;
  sourceKeys: string[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { toast } = useToast();
  const [form, setForm] = useState<ProfileIn>(
    profile ? profileToInput(profile) : { name: "", include_keywords: [], exclude_keywords: [], synonyms: [] }
  );
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!form.name.trim()) {
      toast("نام پروفایل الزامی است", "error");
      return;
    }
    setBusy(true);
    try {
      if (profile) {
        await api.campaigns.update(profile.id, form);
        toast("پروفایل به‌روزرسانی شد", "success");
      } else {
        await api.campaigns.create(form);
        toast("پروفایل جدید ایجاد شد", "success");
      }
      onSaved();
    } catch (err) {
      toast(err instanceof ApiError ? err.detail : "ذخیره ناموفق بود", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={profile ? `ویرایش پروفایل — ${profile.name}` : "پروفایل جستجوی جدید"}
      wide
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            انصراف
          </button>
          <button type="button" className="btn-primary" onClick={save} disabled={busy}>
            {busy ? "در حال ذخیره…" : "ذخیره پروفایل"}
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label="نام پروفایل" required>
            <Input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
          </Field>
          <Field label="دسته خدمت (اختیاری)">
            <Input
              value={form.service_category ?? ""}
              onChange={(e) => setForm((f) => ({ ...f, service_category: e.target.value }))}
              placeholder="software | design | ai | …"
            />
          </Field>
          <Field label={`اولویت (۱ تا ۱۰) — فعلی: ${faNum(form.priority ?? 5)}`}>
            <input
              type="range"
              min={1}
              max={10}
              value={form.priority ?? 5}
              onChange={(e) => setForm((f) => ({ ...f, priority: Number(e.target.value) }))}
              className="w-full accent-primary-600"
              aria-label="اولویت پروفایل"
            />
          </Field>
          <Field label="حداقل بودجه (اختیاری — ریال)">
            <Input
              type="number"
              value={form.min_budget ?? ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, min_budget: e.target.value === "" ? null : Number(e.target.value) }))
              }
            />
          </Field>
        </div>

        <div className="flex flex-wrap gap-6">
          <Toggle
            checked={form.is_active ?? true}
            onChange={(v) => setForm((f) => ({ ...f, is_active: v }))}
            label="فعال"
          />
          <Toggle
            checked={form.semantic_enabled ?? true}
            onChange={(v) => setForm((f) => ({ ...f, semantic_enabled: v }))}
            label="جستجوی معنایی"
          />
          <Toggle
            checked={form.exact_match_only ?? false}
            onChange={(v) => setForm((f) => ({ ...f, exact_match_only: v }))}
            label="فقط تطابق دقیق"
          />
        </div>

        <ChipsField
          label="کلیدواژه‌های شامل (include)"
          hint="آگهی‌هایی که حداقل یکی از این کلیدواژه‌ها را داشته باشند کشف می‌شوند."
          items={form.include_keywords ?? []}
          onChange={(items) => setForm((f) => ({ ...f, include_keywords: items }))}
        />
        <ChipsField
          label="کلیدواژه‌های استثنا (exclude)"
          hint="آگهی‌های دارای این کلیدواژه‌ها حذف می‌شوند (مثلاً «استخدام»)."
          items={form.exclude_keywords ?? []}
          onChange={(items) => setForm((f) => ({ ...f, exclude_keywords: items }))}
        />
        <ChipsField
          label="مترادف‌ها (synonym)"
          hint="برای گسترش جستجو با واژه‌های هم‌معنی."
          items={form.synonyms ?? []}
          onChange={(items) => setForm((f) => ({ ...f, synonyms: items }))}
        />

        <div>
          <p className="label">دامنه منابع (خالی = همه منابع فعال)</p>
          <div className="flex flex-wrap gap-2">
            {sourceKeys.map((k) => {
              const selected = (form.source_keys ?? []).includes(k);
              return (
                <button
                  key={k}
                  type="button"
                  onClick={() =>
                    setForm((f) => ({
                      ...f,
                      source_keys: selected
                        ? (f.source_keys ?? []).filter((x) => x !== k)
                        : [...(f.source_keys ?? []), k],
                    }))
                  }
                  aria-pressed={selected}
                  className={`rounded-full border px-3 py-1 text-[11px] font-medium transition-colors ${
                    selected
                      ? "border-primary-600 bg-primary-600 text-white"
                      : "border-slate-300 bg-white text-slate-600 hover:border-primary-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                  }`}
                >
                  {k}
                </button>
              );
            })}
            {!sourceKeys.length && <span className="text-[11px] text-slate-400">منبعی در دسترس نیست</span>}
          </div>
        </div>

        <ChipsField
          label="صنایع هدف (اختیاری)"
          items={form.industries ?? []}
          onChange={(items) => setForm((f) => ({ ...f, industries: items }))}
        />
        <ChipsField
          label="انواع پروژه (اختیاری)"
          items={form.project_types ?? []}
          onChange={(items) => setForm((f) => ({ ...f, project_types: items }))}
        />
      </div>
    </Modal>
  );
}

function ChipsField({
  label,
  hint,
  items,
  onChange,
}: {
  label: string;
  hint?: string;
  items: string[];
  onChange: (items: string[]) => void;
}) {
  const [draft, setDraft] = useState("");

  function add() {
    const v = draft.trim();
    if (v && !items.includes(v)) onChange([...items, v]);
    setDraft("");
  }

  return (
    <div>
      <p className="label">{label}</p>
      <div className="flex flex-wrap gap-1.5 rounded-lg border border-slate-300 bg-white p-2 dark:border-slate-700 dark:bg-slate-950">
        {items.map((it) => (
          <span
            key={it}
            className="inline-flex items-center gap-1 rounded-full bg-primary-50 px-2.5 py-1 text-[11px] font-medium text-primary-700 dark:bg-primary-900/40 dark:text-primary-300"
          >
            {it}
            <button
              type="button"
              onClick={() => onChange(items.filter((x) => x !== it))}
              aria-label={`حذف «${it}»`}
              className="opacity-60 hover:opacity-100"
            >
              <X size={12} aria-hidden />
            </button>
          </span>
        ))}
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          onBlur={add}
          placeholder="تایپ کنید و Enter بزنید…"
          aria-label={label}
          className="min-w-[10rem] flex-1 bg-transparent px-1 py-0.5 text-xs focus:outline-none"
        />
      </div>
      {hint && <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{hint}</p>}
    </div>
  );
}
