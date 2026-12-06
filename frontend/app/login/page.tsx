"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
  Sparkles,
  UserRound,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { BrandLogo, useBranding } from "@/lib/branding";
import { ApiError, api } from "@/lib/api";
import { Spinner } from "@/components/Loading";

type Mode = "login" | "register" | "forgot";

const FEATURES = [
  { icon: Sparkles, text: "کشف خودکار فرصت‌ها از منابع معتبر" },
  { icon: ShieldCheck, text: "تأیید انسانی پیش از هر ارسال" },
  { icon: Mail, text: "خط بازاریابی و پیگیری هوشمند سرنخ‌ها" },
];

export default function LoginPage() {
  const { login, user, loading } = useAuth();
  const { branding } = useBranding();
  const router = useRouter();

  const [mode, setMode] = useState<Mode>("login");

  // login
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  // register
  const [regName, setRegName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regUser, setRegUser] = useState("");
  const [regPass, setRegPass] = useState("");
  // forgot
  const [identifier, setIdentifier] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
    setNotice(null);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === "login") {
        await login(username.trim(), password);
        return;
      }
      if (mode === "register") {
        const r = await api.auth.register({
          username: regUser.trim(),
          email: regEmail.trim(),
          password: regPass,
          full_name: regName.trim(),
        });
        setNotice(r.message);
        setRegName(""); setRegEmail(""); setRegUser(""); setRegPass("");
        setMode("login");
        return;
      }
      // forgot
      const r = await api.auth.forgotPassword(identifier.trim());
      setNotice(r.message);
      setIdentifier("");
      return;
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "عملیات ناموفق بود؛ لطفاً دوباره تلاش کنید.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-4" dir="rtl">
      {/* 3D faded gradient backdrop */}
      <div aria-hidden className="absolute inset-0 -z-10 bg-gradient-to-br from-indigo-50 via-white to-violet-100 dark:from-[#070b16] dark:via-[#0b1220] dark:to-[#160f2e]" />
      <div aria-hidden className="absolute -top-32 right-[-10%] -z-10 h-[42rem] w-[42rem] rounded-full bg-indigo-400/30 blur-[120px] dark:bg-indigo-700/25" />
      <div aria-hidden className="absolute bottom-[-18%] left-[-12%] -z-10 h-[40rem] w-[40rem] rounded-full bg-violet-400/30 blur-[120px] dark:bg-fuchsia-700/20" />
      <div aria-hidden className="absolute left-1/2 top-1/2 -z-10 h-[26rem] w-[26rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-sky-300/20 blur-[100px] dark:bg-sky-800/15" />
      {/* subtle perspective grid for the 3D feel */}
      <div aria-hidden className="absolute inset-0 -z-10 opacity-[0.06] dark:opacity-[0.1]"
        style={{ backgroundImage: "linear-gradient(120deg, transparent 0, transparent 49%, rgba(99,102,241,0.9) 50%, transparent 51%), linear-gradient(60deg, transparent 0, transparent 49%, rgba(139,92,246,0.9) 50%, transparent 51%)", backgroundSize: "60px 60px", transform: "perspective(800px) rotateX(38deg) scale(1.6)", transformOrigin: "center" }} />

      <div className="grid w-full max-w-5xl overflow-hidden rounded-3xl border border-white/40 bg-white/70 shadow-2xl shadow-indigo-900/20 backdrop-blur-xl dark:border-white/10 dark:bg-slate-900/55 lg:grid-cols-2">
        {/* Branding column (right in RTL) */}
        <section className="relative hidden flex-col justify-between bg-gradient-to-br from-indigo-600 via-violet-600 to-fuchsia-600 p-8 text-white lg:flex">
          <div aria-hidden className="absolute inset-0 opacity-20" style={{ backgroundImage: "radial-gradient(circle at 20% 20%, rgba(255,255,255,0.5), transparent 40%), radial-gradient(circle at 80% 70%, rgba(255,255,255,0.35), transparent 45%)" }} />
          <div className="relative">
            <BrandLogo className="h-20 w-20 rounded-2xl shadow-lg shadow-black/20 ring-1 ring-white/30" rounded="rounded-2xl" />
            <h1 className="mt-6 text-2xl font-extrabold leading-9">{branding.login_title}</h1>
            <p className="mt-2 text-sm text-white/80">{branding.login_tagline}</p>
          </div>
          <ul className="relative mt-8 space-y-3">
            {FEATURES.map((f) => (
              <li key={f.text} className="flex items-center gap-3 text-sm text-white/90">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/15 ring-1 ring-white/25">
                  <f.icon size={16} aria-hidden />
                </span>
                {f.text}
              </li>
            ))}
          </ul>
          <p className="relative mt-8 text-[11px] text-white/60">
            {branding.company_name} — نسخه ۱٫۰ · دسترسی فقط برای کاربران مجاز
          </p>
        </section>

        {/* Form column (left in RTL) */}
        <section className="p-7 sm:p-9">
          {/* mobile brand header */}
          <div className="mb-6 flex flex-col items-center gap-2 text-center lg:hidden">
            <BrandLogo className="h-16 w-16 rounded-2xl shadow-lg shadow-slate-900/10" rounded="rounded-2xl" />
            <h1 className="text-lg font-extrabold text-slate-800 dark:text-slate-100">{branding.login_title}</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">{branding.login_tagline}</p>
          </div>

          {/* mode tabs */}
          <div className="mb-6 grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1 text-xs font-semibold dark:bg-slate-800/70">
            {([
              { k: "login", label: "ورود" },
              { k: "register", label: "ثبت‌نام" },
              { k: "forgot", label: "فراموشی رمز" },
            ] as const).map((t) => (
              <button
                key={t.k}
                type="button"
                onClick={() => switchMode(t.k)}
                className={`rounded-lg px-2 py-2 transition-colors ${
                  mode === t.k
                    ? "bg-white text-indigo-700 shadow-sm dark:bg-slate-950 dark:text-indigo-300"
                    : "text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <h2 className="mb-1 text-lg font-bold text-slate-800 dark:text-slate-100">
            {mode === "login" ? "ورود به سامانه" : mode === "register" ? "ساخت حساب کاربری" : "بازیابی رمز عبور"}
          </h2>
          <p className="mb-5 text-xs text-slate-500 dark:text-slate-400">
            {mode === "login"
              ? "با نام کاربری و رمز عبور خود وارد شوید."
              : mode === "register"
                ? "پس از ثبت‌نام، حساب شما نیاز به تأیید مدیر دارد تا فعال شود."
                : "نام کاربری یا ایمیل خود را وارد کنید تا درخواست بازیابی ثبت شود."}
          </p>

          {notice && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs font-medium text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
              <CheckCircle2 size={15} className="mt-0.5 shrink-0" aria-hidden />
              <span>{notice}</span>
            </div>
          )}

          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            {mode === "login" && (
              <>
                <LabeledInput id="username" label="نام کاربری" icon={<UserRound size={16} aria-hidden />}
                  value={username} onChange={setUsername} type="text" autoComplete="username" placeholder="username" required />
                <LabeledInput id="password" label="رمز عبور" icon={<Lock size={16} aria-hidden />}
                  value={password} onChange={setPassword} type="password" autoComplete="current-password" placeholder="••••••••" required />
              </>
            )}

            {mode === "register" && (
              <>
                <LabeledInput id="rname" label="نام و نام خانوادگی" icon={<UserRound size={16} aria-hidden />}
                  value={regName} onChange={setRegName} type="text" autoComplete="name" placeholder="نام کامل" />
                <LabeledInput id="remail" label="ایمیل" icon={<Mail size={16} aria-hidden />}
                  value={regEmail} onChange={setRegEmail} type="email" autoComplete="email" placeholder="you@example.com" required />
                <LabeledInput id="ruser" label="نام کاربری" icon={<UserRound size={16} aria-hidden />}
                  value={regUser} onChange={setRegUser} type="text" autoComplete="username" placeholder="username" required />
                <LabeledInput id="rpass" label="رمز عبور" icon={<Lock size={16} aria-hidden />}
                  value={regPass} onChange={setRegPass} type="password" autoComplete="new-password" placeholder="حداقل ۸ نویسه" required />
              </>
            )}

            {mode === "forgot" && (
              <LabeledInput id="ident" label="نام کاربری یا ایمیل" icon={<KeyRound size={16} aria-hidden />}
                value={identifier} onChange={setIdentifier} type="text" autoComplete="username" placeholder="username یا you@example.com" required />
            )}

            {error && (
              <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
                {error}
              </p>
            )}

            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy ? <Spinner size={16} label="در حال پردازش" /> : null}
              {busy
                ? "در حال پردازش…"
                : mode === "login"
                  ? "ورود به سامانه"
                  : mode === "register"
                    ? "ثبت‌نام و ارسال برای تأیید"
                    : "ثبت درخواست بازیابی"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
            {mode === "login" ? (
              <>
                <button type="button" className="hover:text-indigo-600 dark:hover:text-indigo-400" onClick={() => switchMode("forgot")}>
                  رمز عبور را فراموش کرده‌اید؟
                </button>
                <button type="button" className="inline-flex items-center gap-1 font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400" onClick={() => switchMode("register")}>
                  ساخت حساب جدید <ArrowLeft size={13} aria-hidden />
                </button>
              </>
            ) : (
              <button type="button" className="inline-flex items-center gap-1 font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400" onClick={() => switchMode("login")}>
                <ArrowLeft size={13} aria-hidden /> بازگشت به ورود
              </button>
            )}
          </div>

          <p className="mt-4 text-center text-[11px] text-slate-400 dark:text-slate-500">
            {mode === "register"
              ? "حساب تازه‌ساخته‌شده تا تأیید مدیر غیرفعال می‌ماند."
              : "دسترسی فقط برای کاربران مجاز فایاتک امکان‌پذیر است."}
          </p>
        </section>
      </div>
    </main>
  );
}

function LabeledInput({
  id, label, icon, value, onChange, type, autoComplete, placeholder, required,
}: {
  id: string;
  label: string;
  icon: React.ReactNode;
  value: string;
  onChange: (v: string) => void;
  type: string;
  autoComplete?: string;
  placeholder?: string;
  required?: boolean;
}) {
  return (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      <div className="relative">
        <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">{icon}</span>
        <input
          id={id}
          type={type}
          autoComplete={autoComplete}
          required={required}
          dir="ltr"
          className="input pr-9 text-left"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
        />
      </div>
    </div>
  );
}
