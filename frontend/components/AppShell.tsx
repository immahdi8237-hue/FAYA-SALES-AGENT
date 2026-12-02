"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { getToken } from "@/lib/api";
import { Sidebar } from "@/components/Sidebar";
import { Topbar } from "@/components/Topbar";
import { LoadingBlock } from "@/components/Loading";

/**
 * پوسته صفحات محافظت‌شده:
 * - گارد سمت کلاینت: بدون توکن → /login؛ در حال بازیابی نشست → اسپینر
 * - سایدبار RTL + تاپ‌بار + ناحیه محتوا
 */
export function AppShell({ title, children }: { title: string; children: ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user && !getToken()) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || (!user && getToken())) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingBlock label="در حال بررسی نشست کاربری…" />
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="min-h-screen">
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="lg:mr-64">
        <Topbar title={title} onMenuClick={() => setMobileOpen(true)} />
        <main className="mx-auto max-w-[1400px] p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
