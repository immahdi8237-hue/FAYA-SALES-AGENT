/** ابزارهای قالب‌بندی فارسی: ارقام فارسی، تاریخ جلالی، مبالغ ریال/تومان. */

const FA_DIGITS = ["۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹"];

/** تبدیل ارقام لاتین به فارسی (بدون تغییر سایر نویسه‌ها). */
export function faDigits(input: string | number): string {
  return String(input).replace(/[0-9]/g, (d) => FA_DIGITS[Number(d)]);
}

/** قالب عدد با جداکننده هزارگان فارسی (٬). */
export function faNum(value: number | string | null | undefined, fractionDigits = 0): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  const formatted = n.toLocaleString("fa-IR", {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  });
  return formatted;
}

/** قالب مبلغ ریالی — مثال: ۱۵۰٬۰۰۰٬۰۰۰ ریال */
export function formatIRR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) return "—";
  return `${faNum(Math.round(amount))} ریال`;
}

/** قالب مبلغ بر حسب تومان. */
export function formatToman(amountIrr: number | null | undefined): string {
  if (amountIrr === null || amountIrr === undefined) return "—";
  return `${faNum(Math.round(amountIrr / 10))} تومان`;
}

/** نمایش فشرده مبالغ بزرگ (مثلاً ۱٫۵ میلیارد ریال). */
export function formatMoneyShort(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "—";
  const abs = Math.abs(amount);
  if (abs >= 1_000_000_000) return `${faNum((amount / 1_000_000_000).toFixed(1).replace(".", "."))} میلیارد ریال`;
  if (abs >= 1_000_000) return `${faNum((amount / 1_000_000).toFixed(1).replace(".", "."))} میلیون ریال`;
  if (abs >= 1_000) return `${faNum((amount / 1_000).toFixed(0))} هزار ریال`;
  return `${faNum(amount)} ریال`;
}

const dateFmt = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
  year: "numeric",
  month: "long",
  day: "numeric",
});

const dateTimeFmt = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

const timeFmt = new Intl.DateTimeFormat("fa-IR", { hour: "2-digit", minute: "2-digit" });

/** تاریخ جلالی — مثال: ۱۲ آذر ۱۴۰۵ */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return dateFmt.format(d);
}

/** تاریخ و ساعت جلالی — مثال: ۱۴۰۵/۰۹/۱۲ ۱۴:۳۰ */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return dateTimeFmt.format(d);
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return timeFmt.format(d);
}

/** زمان نسبی — مثال: ۵ دقیقه پیش / ۲ روز پیش / در ۳ ساعت آینده */
export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diffSec = Math.round((d.getTime() - Date.now()) / 1000);
  const abs = Math.abs(diffSec);
  const suffix = diffSec < 0 ? "پیش" : "دیگر";
  if (abs < 60) return diffSec < 0 ? "لحظاتی پیش" : `کمتر از یک دقیقه ${suffix}`;
  const units: Array<[number, string]> = [
    [60, "دقیقه"],
    [3600, "ساعت"],
    [86400, "روز"],
    [2592000, "هفته"],
  ];
  let value = abs;
  let unit = "دقیقه";
  if (abs < 3600) {
    value = Math.round(abs / 60);
    unit = "دقیقه";
  } else if (abs < 86400) {
    value = Math.round(abs / 3600);
    unit = "ساعت";
  } else if (abs < 2592000) {
    value = Math.round(abs / 86400);
    unit = "روز";
  } else {
    value = Math.round(abs / 2592000);
    unit = "ماه";
  }
  void units;
  return `${faNum(value)} ${unit} ${suffix}`;
}

/** درصد با رقم فارسی — مثال: ۴۵٪ */
export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${faNum(value.toFixed(digits))}٪`;
}

/** امتیاز ۰ تا ۱۰۰ با رقم فارسی. */
export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return faNum(Math.round(value));
}
