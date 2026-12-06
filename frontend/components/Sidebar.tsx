"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bell,
  Cable,
  CalendarClock,
  FileBarChart,
  FolderKanban,
  KanbanSquare,
  LayoutDashboard,
  Lightbulb,
  Megaphone,
  MessagesSquare,
  Palette,
  Settings,
  Target,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { BrandLogo, useBranding } from "@/lib/branding";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles?: string[];
  matchPrefix?: string;
  exact?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "داشبورد", icon: LayoutDashboard },
  { href: "/opportunities", label: "فرصت‌ها", icon: Lightbulb },
  { href: "/pipeline", label: "پایپلاین فروش", icon: KanbanSquare },
  { href: "/projects", label: "پروژه‌ها", icon: FolderKanban },
  { href: "/conversations", label: "مکالمات", icon: MessagesSquare },
  { href: "/sources", label: "منابع", icon: Cable },
  { href: "/campaigns", label: "کمپین‌های جستجو", icon: Target },
  { href: "/marketing", label: "بازاریابی", icon: Megaphone },
  { href: "/operations", label: "عملیات روزانه", icon: CalendarClock },
  { href: "/reports", label: "گزارش‌ها", icon: FileBarChart },
  { href: "/notifications", label: "اعلان‌ها", icon: Bell },
  {
    href: "/users",
    label: "کاربران",
    icon: Users,
    roles: ["admin", "sales_manager"],
  },
  { href: "/admin", label: "مدیریت سیستم", icon: Settings, roles: ["admin"], exact: true },
  { href: "/admin/branding", label: "هویت بصری", icon: Palette, roles: ["admin"] },
];

export function Sidebar({
  mobileOpen,
  onClose,
}: {
  mobileOpen: boolean;
  onClose: () => void;
}) {
  const pathname = usePathname();
  const { user } = useAuth();
  const { branding } = useBranding();

  const items = NAV_ITEMS.filter((item) => !item.roles || (user && item.roles.includes(user.role)));

  const isActive = (item: NavItem) => {
    const prefix = item.matchPrefix ?? item.href;
    if (item.exact) return pathname === prefix;
    return pathname === prefix || pathname.startsWith(`${prefix}/`);
  };

  return (
    <>
      {/* پوشش موبایل */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-sm lg:hidden"
          onClick={onClose}
          aria-hidden
        />
      )}
      <aside
        className={`fixed inset-y-0 right-0 z-50 flex w-64 flex-col border-l border-slate-200 bg-white transition-transform dark:border-slate-800 dark:bg-slate-900 lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "translate-x-full"
        }`}
        aria-label="منوی اصلی"
      >
        <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <Link href="/dashboard" className="flex items-center gap-2.5" onClick={onClose}>
            <BrandLogo className="h-9 w-9" />
            <span className="leading-tight">
              <span className="block text-sm font-extrabold text-slate-800 dark:text-slate-100">
                {branding.company_name}
              </span>
              <span className="block text-[11px] text-slate-500 dark:text-slate-400">
                {branding.tagline}
              </span>
            </span>
          </Link>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
            aria-label="بستن منو"
          >
            <X size={18} aria-hidden />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3">
          <ul className="space-y-1">
            {items.map((item) => {
              const Icon = item.icon;
              const active = isActive(item);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onClose}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:ring-primary-500 ${
                      active
                        ? "bg-primary-50 text-primary-700 dark:bg-primary-900/30 dark:text-primary-300"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                    }`}
                  >
                    <Icon size={18} aria-hidden className={active ? "text-primary-600 dark:text-primary-400" : ""} />
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="border-t border-slate-200 px-5 py-3 text-[11px] text-slate-400 dark:border-slate-800 dark:text-slate-500">
          نسخه ۱٫۰ — FAYA Sales Agent
        </div>
      </aside>
    </>
  );
}
