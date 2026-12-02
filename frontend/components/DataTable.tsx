"use client";

import { useMemo, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { EmptyState } from "@/components/EmptyState";
import { faNum } from "@/lib/format";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  sortValue?: (row: T) => string | number | null;
  className?: string;
}

export interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  keyOf: (row: T) => string | number;
  onRowClick?: (row: T) => void;
  emptyTitle?: string;
  emptyDescription?: string;
  /** صفحه‌بندی سمت سرور */
  page?: number;
  pageSize?: number;
  total?: number;
  onPageChange?: (page: number) => void;
  /** فعال‌سازی مرتب‌سازی سمت کلاینت */
  clientSort?: boolean;
}

export function DataTable<T>({
  columns,
  rows,
  keyOf,
  onRowClick,
  emptyTitle = "رکوردی یافت نشد",
  emptyDescription,
  page,
  pageSize,
  total,
  onPageChange,
  clientSort = false,
}: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const sortedRows = useMemo(() => {
    if (!clientSort || !sortKey) return rows;
    const col = columns.find((c) => c.key === sortKey);
    if (!col?.sortValue) return rows;
    const arr = [...rows];
    arr.sort((a, b) => {
      const va = col.sortValue?.(a) ?? "";
      const vb = col.sortValue?.(b) ?? "";
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      if (va === vb) return 0;
      const cmp = va > vb ? 1 : -1;
      return sortDir === "asc" ? cmp : -cmp;
    });
    return arr;
  }, [rows, clientSort, sortKey, sortDir, columns]);

  const serverPaged = onPageChange && page !== undefined && total !== undefined && pageSize !== undefined;
  const totalPages = serverPaged ? Math.max(1, Math.ceil(total / (pageSize ?? 20))) : 1;

  const onSort = (key: string) => {
    if (!clientSort) return;
    const col = columns.find((c) => c.key === key);
    if (!col?.sortValue) return;
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-right text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              {columns.map((c) => {
                const sortable = clientSort && Boolean(c.sortValue);
                return (
                  <th
                    key={c.key}
                    scope="col"
                    className={`whitespace-nowrap px-4 py-3 font-medium ${c.className ?? ""} ${
                      sortable ? "cursor-pointer select-none hover:text-slate-700 dark:hover:text-slate-200" : ""
                    }`}
                    onClick={() => onSort(c.key)}
                    aria-sort={
                      sortKey === c.key ? (sortDir === "asc" ? "ascending" : "descending") : undefined
                    }
                  >
                    {c.header}
                    {sortKey === c.key && <span aria-hidden>{sortDir === "asc" ? " ↑" : " ↓"}</span>}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {sortedRows.map((row) => (
              <tr
                key={keyOf(row)}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={`border-b border-slate-100 transition-colors last:border-0 dark:border-slate-800/60 ${
                  onRowClick
                    ? "cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50"
                    : ""
                }`}
              >
                {columns.map((c) => (
                  <td key={c.key} className={`px-4 py-3 align-middle ${c.className ?? ""}`}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {serverPaged && (
        <nav
          className="flex items-center justify-between gap-3 border-t border-slate-200 px-4 py-3 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400"
          aria-label="صفحه‌بندی"
        >
          <span>
            مجموع: <strong className="num">{faNum(total ?? 0)}</strong> رکورد — صفحه{" "}
            <strong className="num">{faNum(page ?? 1)}</strong> از{" "}
            <strong className="num">{faNum(totalPages)}</strong>
          </span>
          <span className="flex items-center gap-1">
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={(page ?? 1) <= 1}
              onClick={() => onPageChange?.((page ?? 1) - 1)}
              aria-label="صفحه قبل"
            >
              <ChevronRight size={14} aria-hidden />
              قبلی
            </button>
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={(page ?? 1) >= totalPages}
              onClick={() => onPageChange?.((page ?? 1) + 1)}
              aria-label="صفحه بعد"
            >
              بعدی
              <ChevronLeft size={14} aria-hidden />
            </button>
          </span>
        </nav>
      )}
    </div>
  );
}
