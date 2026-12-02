"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Lock, Sparkles, UserRound } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { Spinner } from "@/components/Loading";

export default function LoginPage() {
  const { login, user, loading } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "ورود ناموفق بود؛ لطفاً دوباره تلاش کنید."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-100 via-white to-indigo-50 p-4 dark:from-[#0b1220] dark:via-slate-950 dark:to-indigo-950/40">
      <div className="w-full max-w-md">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary-600 text-white shadow-lg shadow-primary-600/25">
            <Sparkles size={26} aria-hidden />
          </span>
          <div>
            <h1 className="text-xl font-extrabold text-slate-800 dark:text-slate-100">
              فایاتک — عامل فروش هوشمند
            </h1>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              کشف، تحلیل و پیگیری خودکار فرصت‌های فروش
            </p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="card space-y-4 p-6" noValidate>
          <div>
            <label htmlFor="username" className="label">
              نام کاربری
            </label>
            <div className="relative">
              <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">
                <UserRound size={16} aria-hidden />
              </span>
              <input
                id="username"
                type="text"
                autoComplete="username"
                required
                dir="ltr"
                className="input pr-9 text-left"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="username"
              />
            </div>
          </div>

          <div>
            <label htmlFor="password" className="label">
              رمز عبور
            </label>
            <div className="relative">
              <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">
                <Lock size={16} aria-hidden />
              </span>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                dir="ltr"
                className="input pr-9 text-left"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>
          </div>

          {error && (
            <p
              role="alert"
              className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
            >
              {error}
            </p>
          )}

          <button type="submit" className="btn-primary w-full" disabled={busy}>
            {busy ? <Spinner size={16} label="در حال ورود" /> : null}
            {busy ? "در حال ورود…" : "ورود به سامانه"}
          </button>
        </form>

        <p className="mt-4 text-center text-[11px] text-slate-400 dark:text-slate-500">
          دسترسی فقط برای کاربران مجاز فایاتک امکان‌پذیر است.
        </p>
      </div>
    </main>
  );
}
