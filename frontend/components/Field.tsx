"use client";

import { forwardRef, useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

export function Field({
  label,
  children,
  hint,
  required,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
  required?: boolean;
}) {
  return (
    <div>
      <label className="label">
        {label}
        {required && <span className="mr-1 text-rose-500" aria-hidden>*</span>}
      </label>
      {children}
      {hint && <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{hint}</p>}
    </div>
  );
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className = "", id, ...props }, ref) {
    const autoId = useId();
    return <input id={id ?? autoId} ref={ref} dir="auto" className={`input ${className}`} {...props} />;
  }
);

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className = "", id, ...props }, ref) {
    const autoId = useId();
    return (
      <textarea
        id={id ?? autoId}
        ref={ref}
        dir="auto"
        rows={props.rows ?? 3}
        className={`input resize-y leading-6 ${className}`}
        {...props}
      />
    );
  }
);

export interface SelectOption {
  value: string;
  label: string;
}

export function Select({
  options,
  className = "",
  id,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { options: SelectOption[] }) {
  const autoId = useId();
  return (
    <select id={id ?? autoId} dir="auto" className={`input ${className}`} {...props}>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  disabled,
  id,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label?: string;
  disabled?: boolean;
  id?: string;
}) {
  const autoId = useId();
  const inputId = id ?? autoId;
  return (
    <label
      htmlFor={inputId}
      className={`inline-flex cursor-pointer items-center gap-2 text-sm ${
        disabled ? "cursor-not-allowed opacity-50" : ""
      }`}
    >
      <button
        type="button"
        id={inputId}
        role="switch"
        aria-checked={checked}
        aria-label={label ?? "کلید تغییر وضعیت"}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-1 dark:focus-visible:ring-offset-slate-900 ${
          checked ? "bg-primary-600" : "bg-slate-300 dark:bg-slate-700"
        }`}
      >
        <span
          className={`inline-block h-4.5 w-4.5 transform rounded-full bg-white shadow transition-transform ${
            checked ? "-translate-x-1" : "-translate-x-5.5"
          }`}
          style={{ height: "1.125rem", width: "1.125rem" }}
        />
      </button>
      {label && <span className="text-slate-700 dark:text-slate-300">{label}</span>}
    </label>
  );
}

export function Checkbox({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <label className={`inline-flex items-center gap-2 text-sm ${disabled ? "opacity-50" : "cursor-pointer"}`}>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 rounded border-slate-300 text-primary-600 focus:ring-primary-500 dark:border-slate-600 dark:bg-slate-900"
      />
      <span className="text-slate-700 dark:text-slate-300">{label}</span>
    </label>
  );
}
