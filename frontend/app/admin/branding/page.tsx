"use client";

import { useEffect, useRef, useState } from "react";
import { ImagePlus, RotateCcw, Save, ShieldAlert, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SectionCard } from "@/components/SectionCard";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { CardSkeleton, LoadingBlock } from "@/components/Loading";
import { Field, Input } from "@/components/Field";
import { useToast } from "@/components/Toast";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { useBranding } from "@/lib/branding";
import { api, type BrandingOut } from "@/lib/api";

// mirrors the backend raster allow-list; SVG is excluded because it can carry script
const ACCEPTED = "image/png,image/jpeg,image/webp,image/gif";
const MAX_BYTES = 750 * 1024;

const EMPTY_FORM: BrandingOut = {
  company_name: "",
  tagline: "",
  login_title: "",
  login_tagline: "",
  logo_url: "/brand/logo.png",
};

export default function BrandingPage() {
  return (
    <AppShell title="هویت بصری">
      <BrandingContent />
    </AppShell>
  );
}

function BrandingContent() {
  const { isAdmin, loading } = useAuth();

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
  return <BrandingEditor />;
}

function BrandingEditor() {
  const toast = useToast();
  const { refresh } = useBranding();
  const loaded = useApi(() => api.branding.get(), []);
  const fileRef = useRef<HTMLInputElement>(null);

  const [form, setForm] = useState<BrandingOut | null>(null);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);

  // hydrate the form once from the resolved (defaults-filled) branding
  useEffect(() => {
    if (loaded.data && !form) setForm({ ...EMPTY_FORM, ...loaded.data });
  }, [loaded.data, form]);

  const set = <K extends keyof BrandingOut>(key: K, value: BrandingOut[K]) =>
    setForm((prev) => (prev ? { ...prev, [key]: value } : prev));

  const onFile = (file: File | undefined) => {
    if (!file) return;
    if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type)) {
      toast.error("فقط فایل PNG/JPEG/WebP/GIF مجاز است");
      return;
    }
    if (file.size > MAX_BYTES) {
      toast.error("حجم لوگو باید کمتر از ۷۵۰ کیلوبایت باشد");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => set("logo_url", String(reader.result));
    reader.onerror = () => toast.error("خواندن فایل لوگو ناموفق بود");
    reader.readAsDataURL(file);
  };

  const save = async () => {
    if (!form) return;
    setSaving(true);
    try {
      await api.admin.setBranding(form);
      toast.success("هویت بصری ذخیره شد");
      await refresh();
      loaded.reload();
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در ذخیره هویت بصری");
    } finally {
      setSaving(false);
    }
  };

  const resetAll = async () => {
    setResetting(true);
    try {
      await api.admin.setBranding({
        company_name: "",
        tagline: "",
        login_title: "",
        login_tagline: "",
        logo_url: "",
      });
      const resolved = await api.branding.get();
      setForm({ ...EMPTY_FORM, ...resolved });
      await refresh();
      toast.success("هویت بصری به پیش‌فرض بازنشانی شد");
    } catch (err) {
      toast.error(err instanceof Error && err.message ? err.message : "خطا در بازنشانی هویت بصری");
    } finally {
      setResetting(false);
    }
  };

  if (loaded.loading || !form) return <CardSkeleton count={2} />;
  if (loaded.error) return <ErrorState message={loaded.error} onRetry={loaded.reload} />;

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <SectionCard
        title="هویت بصری"
        description="نام، شعار و لوگوی نمایش‌داده‌شده در نوار کناری و صفحه ورود. تغییرات پس از ذخیره بلافاصله اعمال می‌شود."
        actions={
          <>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => void resetAll()}
              disabled={resetting || saving}
            >
              <RotateCcw size={14} aria-hidden className="ml-1" />
              {resetting ? "در حال بازنشانی…" : "بازنشانی به پیش‌فرض"}
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={saving}>
              <Save size={14} aria-hidden className="ml-1" />
              {saving ? "در حال ذخیره…" : "ذخیره تغییرات"}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          {/* ------------------------------------------------------------ logo */}
          <div className="flex items-center gap-4">
            <span className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-white ring-1 ring-slate-200 dark:ring-slate-700">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={form.logo_url} alt="پیش‌نمایش لوگو" className="h-full w-full object-contain" />
            </span>
            <div className="flex-1 space-y-2">
              <input
                ref={fileRef}
                type="file"
                accept={ACCEPTED}
                className="hidden"
                onChange={(e) => {
                  onFile(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => fileRef.current?.click()}>
                  <Upload size={14} aria-hidden className="ml-1" />
                  بارگذاری لوگو
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => set("logo_url", "/brand/logo.png")}>
                  <ImagePlus size={14} aria-hidden className="ml-1" />
                  لوگوی پیش‌فرض
                </button>
              </div>
              <p className="text-[11px] leading-5 text-slate-400 dark:text-slate-500">
                PNG/JPEG/WebP/GIF تا ۷۵۰ کیلوبایت. لوگو به‌صورت تصویر پایه۶۴ در تنظیمات ذخیره می‌شود.
              </p>
            </div>
          </div>

          {/* ------------------------------------------------------------ texts */}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="نام شرکت" hint="در نوار کناری نمایش داده می‌شود.">
              <Input value={form.company_name} onChange={(e) => set("company_name", e.target.value)} />
            </Field>
            <Field label="شعار (نوار کناری)">
              <Input value={form.tagline} onChange={(e) => set("tagline", e.target.value)} />
            </Field>
            <Field label="عنوان صفحه ورود">
              <Input value={form.login_title} onChange={(e) => set("login_title", e.target.value)} />
            </Field>
            <Field label="شعار صفحه ورود">
              <Input value={form.login_tagline} onChange={(e) => set("login_tagline", e.target.value)} />
            </Field>
          </div>
        </div>
      </SectionCard>

      {/* ------------------------------------------------------------- preview */}
      <SectionCard title="پیش‌نمایش زنده" description="نمای تقریبی نوار کناری و صفحه ورود با مقادیر فعلی فرم.">
        <div className="space-y-4">
          <div className="flex items-center gap-2.5 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-white ring-1 ring-slate-200 dark:ring-slate-700">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={form.logo_url} alt="" className="h-full w-full object-contain" />
            </span>
            <span className="leading-tight">
              <span className="block text-sm font-extrabold text-slate-800 dark:text-slate-100">
                {form.company_name || "—"}
              </span>
              <span className="block text-[11px] text-slate-500 dark:text-slate-400">{form.tagline || "—"}</span>
            </span>
          </div>

          <div className="flex flex-col items-center gap-3 rounded-xl border border-slate-200 bg-gradient-to-br from-slate-100 via-white to-indigo-50 p-6 text-center dark:border-slate-800 dark:from-[#0b1220] dark:via-slate-950 dark:to-indigo-950/40">
            <span className="flex h-16 w-16 items-center justify-center overflow-hidden rounded-2xl bg-white shadow-lg shadow-slate-900/10 ring-1 ring-slate-200 dark:ring-slate-700">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={form.logo_url} alt="" className="h-full w-full object-contain" />
            </span>
            <div>
              <p className="text-base font-extrabold text-slate-800 dark:text-slate-100">{form.login_title || "—"}</p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{form.login_tagline || "—"}</p>
            </div>
          </div>
        </div>
      </SectionCard>
    </div>
  );
}
