"use client";

import Link from "next/link";
import { UserRound } from "lucide-react";
import { ScorePill } from "@/components/ScorePill";
import { faNum } from "@/lib/format";
import type { BoardColumn } from "@/lib/api";

/**
 * تخته کانبان پایپلاین — جابه‌جایی کارت‌ها با منوی کشویی «انتقال به» (click-to-move).
 */
export function KanbanBoard({
  columns,
  canMove,
  onMove,
}: {
  columns: BoardColumn[];
  canMove: boolean;
  onMove: (oppId: number, stageKey: string) => void;
}) {
  return (
    <div className="flex gap-4 overflow-x-auto pb-4" role="list" aria-label="تخته پایپلاین">
      {columns.map((col) => (
        <div
          key={col.key}
          role="listitem"
          className="flex w-72 shrink-0 flex-col rounded-xl border border-slate-200 bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900/60"
        >
          <header className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
            <h3 className="text-sm font-bold text-slate-700 dark:text-slate-200">{col.name_fa}</h3>
            <span className="num rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-bold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {faNum(col.items.length)}
            </span>
          </header>
          <div className="flex flex-col gap-2.5 overflow-y-auto p-3" style={{ maxHeight: "65vh" }}>
            {col.items.length === 0 && (
              <p className="px-2 py-6 text-center text-[11px] text-slate-400 dark:text-slate-500">
                فرصتی در این مرحله نیست
              </p>
            )}
            {col.items.map((item) => (
              <article
                key={item.id}
                className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-700 dark:bg-slate-900"
              >
                <div className="mb-2 flex items-start justify-between gap-2">
                  <Link
                    href={`/opportunities/${item.id}`}
                    className="line-clamp-2 flex-1 text-xs font-semibold leading-5 text-slate-800 hover:text-primary-600 dark:text-slate-100 dark:hover:text-primary-400"
                  >
                    {item.title}
                  </Link>
                  <ScorePill score={item.score} />
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
                    <UserRound size={12} aria-hidden />
                    <span className="truncate">{item.owner ?? "تخصیص نیافته"}</span>
                  </span>
                  {canMove && (
                    <select
                      aria-label={`انتقال «${item.title}» به مرحله دیگر`}
                      className="max-w-[8.5rem] rounded-md border border-slate-300 bg-white px-1.5 py-1 text-[10px] text-slate-600 focus:border-primary-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300"
                      value=""
                      onChange={(e) => {
                        if (e.target.value) onMove(item.id, e.target.value);
                        e.target.value = "";
                      }}
                    >
                      <option value="">انتقال به…</option>
                      {columns
                        .filter((c) => c.key !== col.key)
                        .map((c) => (
                          <option key={c.key} value={c.key}>
                            {c.name_fa}
                          </option>
                        ))}
                    </select>
                  )}
                </div>
              </article>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
