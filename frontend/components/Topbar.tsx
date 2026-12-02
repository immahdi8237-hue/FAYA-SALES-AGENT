"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Bell, LogOut, Menu, Moon, Sun, UserCircle2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useTheme } from "@/components/ThemeProvider";
import { api } from "@/lib/api";
import { faNum, formatRelative } from "@/lib/format";
import { ROLE_LABELS } from "@/lib/labels";
import type { NotificationOut } from "@/lib/api";

export function Topbar({
  title,
  onMenuClick,
}: {
  title: string;
  onMenuClick: () => void;
}) {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const router = useRouter();

  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationOut[]>([]);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const userMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const res = await api.notifications.unreadCount();
        if (!cancelled) setUnread(res.unread ?? 0);
      } catch {
        /* در دسترس نبودن سرویس اعلان نباید صفحه را بشکند */
      }
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) setOpen(false);
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const toggleDropdown = async () => {
    const next = !open;
    setOpen(next);
    if (next) {
      try {
        const res = await api.notifications.list({ unread_only: false, limit: 8 });
        setItems(res.items ?? []);
      } catch {
        setItems([]);
      }
    }
  };

  return (
    <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur lg:px-6 dark:border-slate-800 dark:bg-slate-900/90">
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
          onClick={onMenuClick}
          aria-label="باز کردن منو"
        >
          <Menu size={20} aria-hidden />
        </button>
        <h1 className="text-base font-extrabold text-slate-800 lg:text-lg dark:text-slate-100">
          {title}
        </h1>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={toggle}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          aria-label={dark ? "حالت روشن" : "حالت تاریک"}
        >
          {dark ? <Sun size={19} aria-hidden /> : <Moon size={19} aria-hidden />}
        </button>

        {/* زنگ اعلان‌ها */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={toggleDropdown}
            className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            aria-label="اعلان‌ها"
            aria-expanded={open}
          >
            <Bell size={19} aria-hidden />
            {unread > 0 && (
              <span className="num absolute -top-0.5 -left-0.5 flex h-4.5 min-w-[1.15rem] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white" style={{ height: "1.15rem" }}>
                {faNum(unread)}
              </span>
            )}
          </button>
          {open && (
            <div className="absolute left-0 mt-2 w-80 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
                <span className="text-xs font-bold text-slate-700 dark:text-slate-200">
                  اعلان‌های اخیر
                </span>
                <Link
                  href="/notifications"
                  className="text-[11px] text-primary-600 hover:underline dark:text-primary-400"
                  onClick={() => setOpen(false)}
                >
                  مشاهده همه
                </Link>
              </div>
              <ul className="max-h-80 overflow-y-auto">
                {items.length === 0 && (
                  <li className="px-4 py-6 text-center text-xs text-slate-500">اعلانی وجود ندارد</li>
                )}
                {items.map((n) => (
                  <li key={n.id}>
                    <Link
                      href={n.link || "/notifications"}
                      onClick={() => setOpen(false)}
                      className="block border-b border-slate-100 px-4 py-3 text-xs last:border-0 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/60"
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className={`font-semibold ${n.status !== "read" ? "text-slate-800 dark:text-slate-100" : "text-slate-500 dark:text-slate-400"}`}>
                          {n.title || "اعلان"}
                        </span>
                        <span className="shrink-0 text-[10px] text-slate-400">
                          {formatRelative(n.created_at)}
                        </span>
                      </span>
                      {n.body && (
                        <span className="mt-1 block truncate text-[11px] text-slate-500 dark:text-slate-400">
                          {n.body}
                        </span>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {/* منوی کاربر */}
        <div className="relative" ref={userMenuRef}>
          <button
            type="button"
            onClick={() => setUserMenuOpen((v) => !v)}
            className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label="منوی کاربر"
            aria-expanded={userMenuOpen}
          >
            <UserCircle2 size={22} aria-hidden />
            <span className="hidden text-xs font-medium sm:block">
              {user?.full_name || user?.username || "کاربر"}
            </span>
          </button>
          {userMenuOpen && (
            <div className="absolute left-0 mt-2 w-56 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
              <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-800">
                <p className="text-sm font-bold text-slate-800 dark:text-slate-100">
                  {user?.full_name || user?.username}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  {ROLE_LABELS[user?.role ?? ""] ?? user?.role}
                  {user?.email ? ` — ${user.email}` : ""}
                </p>
              </div>
              <button
                type="button"
                className="flex w-full items-center gap-2 px-4 py-3 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
                onClick={() => {
                  setUserMenuOpen(false);
                  logout();
                  router.replace("/login");
                }}
              >
                <LogOut size={15} aria-hidden />
                خروج از حساب کاربری
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
