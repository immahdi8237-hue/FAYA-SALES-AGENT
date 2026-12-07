/** برچسب‌ها و رنگ‌های فارسی برای وضعیت‌ها، مراحل، نقش‌ها و سایر کلیدهای بک‌اند. */

export type BadgeTone =
  | "slate"
  | "green"
  | "lime"
  | "amber"
  | "orange"
  | "red"
  | "indigo"
  | "sky"
  | "violet"
  | "rose";

// --------------------------------------------------------------- stages
export const STAGE_LABELS: Record<string, string> = {
  newly_discovered: "تازه کشف‌شده",
  under_analysis: "در حال بررسی",
  qualified: "واجد شرایط",
  proposal_preparing: "در حال آماده‌سازی پیشنهاد",
  awaiting_approval: "در انتظار تأیید",
  proposal_submitted: "پیشنهاد ارسال شد",
  customer_responded: "پاسخ مشتری",
  under_negotiation: "در حال مذاکره",
  meeting_scheduled: "جلسه تنظیم شد",
  won: "موفق",
  lost: "ناموفق",
  archived: "بایگانی",
};

export function stageLabel(key: string | null | undefined, extra?: Record<string, string>): string {
  if (!key) return "—";
  return extra?.[key] ?? STAGE_LABELS[key] ?? key;
}

export const STAGE_TONES: Record<string, BadgeTone> = {
  newly_discovered: "slate",
  under_analysis: "sky",
  qualified: "indigo",
  proposal_preparing: "violet",
  awaiting_approval: "amber",
  proposal_submitted: "sky",
  customer_responded: "lime",
  under_negotiation: "amber",
  meeting_scheduled: "violet",
  won: "green",
  lost: "red",
  archived: "slate",
};

// ------------------------------------------------------------- priorities
export const PRIORITY_LABELS: Record<string, string> = {
  excellent: "فرصت عالی",
  high: "اولویت بالا",
  moderate: "اولویت متوسط",
  low: "اولویت پایین",
  unsuitable: "نامناسب",
  "": "امتیازدهی نشده",
};

export const PRIORITY_TONES: Record<string, BadgeTone> = {
  excellent: "green",
  high: "lime",
  moderate: "amber",
  low: "orange",
  unsuitable: "red",
  "": "slate",
};

// -------------------------------------------------------------- proposals
export const PROPOSAL_STATUS_LABELS: Record<string, string> = {
  draft: "پیش‌نویس",
  awaiting_approval: "در انتظار تأیید",
  approved: "تأییدشده",
  rejected: "ردشده",
  submitted: "ارسال‌شده",
  failed: "ارسال ناموفق",
};

export const PROPOSAL_STATUS_TONES: Record<string, BadgeTone> = {
  draft: "slate",
  awaiting_approval: "amber",
  approved: "green",
  rejected: "red",
  submitted: "sky",
  failed: "rose",
};

export const PROPOSAL_STYLE_LABELS: Record<string, string> = {
  concise: "مختصر",
  technical: "فنی",
  business: "تجاری",
  consultation: "مشاوره‌ای",
};

// ------------------------------------------------------------ submissions
export const SUBMISSION_STATUS_LABELS: Record<string, string> = {
  pending: "در انتظار",
  confirmed: "تأییدشده توسط پلتفرم",
  failed: "ناموفق",
  skipped: "ردشده",
};

export const SUBMISSION_STATUS_TONES: Record<string, BadgeTone> = {
  pending: "amber",
  confirmed: "green",
  failed: "red",
  skipped: "slate",
};

export const SUBMISSION_MODE_LABELS: Record<string, string> = {
  manual: "دستی",
  conditional_auto: "خودکار مشروط",
  autonomous: "خودمختار",
  test: "آزمایشی",
};

// --------------------------------------------------------------- sources
export const SOURCE_STATUS_LABELS: Record<string, string> = {
  implemented: "پیاده‌سازی‌شده",
  configured: "پیکربندی‌شده",
  authenticated: "احراز هویت‌شده",
  tested: "آزمایش‌شده",
  operational: "عملیاتی",
  awaiting_credentials: "نیازمند اطلاعات احراز هویت",
  error: "خطا",
  unknown: "نامشخص",
};

export const SOURCE_STATUS_TONES: Record<string, BadgeTone> = {
  implemented: "slate",
  configured: "sky",
  authenticated: "violet",
  tested: "amber",
  operational: "green",
  awaiting_credentials: "orange",
  error: "red",
  unknown: "slate",
};

export const INTEGRATION_KIND_LABELS: Record<string, string> = {
  official_api: "API رسمی",
  authorized_browser: "مرورگر مجاز",
  public_readonly: "عمومی فقط‌خواندنی",
  partial: "جزئی",
  manual_only: "فقط دستی",
  unavailable: "غیرقابل دسترس",
  test_only: "فقط آزمایشی",
};

export const ACCOUNT_STATUS_LABELS: Record<string, string> = {
  pending: "در انتظار بررسی",
  active: "فعال",
  expired: "منقضی",
  revoked: "لغو شده",
  error: "خطا",
};

export const ACCOUNT_STATUS_TONES: Record<string, BadgeTone> = {
  pending: "amber",
  active: "green",
  expired: "orange",
  revoked: "slate",
  error: "red",
};

export const AUTH_METHOD_LABELS: Record<string, string> = {
  api_key: "کلید API",
  oauth: "OAuth",
  access_token: "توکن دسترسی",
  browser_session: "نشست مرورگر",
  username_password: "نام کاربری/رمز عبور",
};

// ---------------------------------------------------------- conversations
export const NEGOTIATION_STAGE_LABELS: Record<string, string> = {
  initial: "اولیه",
  responded: "پاسخ داده‌شده",
  negotiating: "در حال مذاکره",
  meeting: "جلسه",
  awaiting_human: "در انتظار انسان",
  closed: "بسته‌شده",
};

export const CONVERSATION_STATUS_LABELS: Record<string, string> = {
  active: "فعال",
  closed: "بسته‌شده",
};

export const MESSAGE_DIRECTION_LABELS: Record<string, string> = {
  inbound: "پیام مشتری",
  outbound_ai: "پاسخ ارسال‌شده AI",
  outbound_human: "پاسخ انسانی",
  draft_ai: "پیش‌نویس AI",
};

export const INTENT_LABELS: Record<string, string> = {
  interested: "ابراز علاقه",
  details: "درخواست جزئیات",
  technical: "سؤال فنی",
  price: "سؤال قیمت",
  delivery: "زمان تحویل",
  meeting: "درخواست جلسه",
  portfolio: "درخواست نمونه‌کار",
  scope_negotiation: "مذاکره دامنه کار",
  terms_negotiation: "مذاکره شرایط",
  clarification: "رفع ابهام",
  rejected: "رد پیشنهاد",
  revision: "درخواست اصلاح",
  general: "عمومی",
  suspicious: "مشکوک",
  "": "بدون برچسب",
};

export const SUGGESTED_ACTION_LABELS: Record<string, string> = {
  auto_reply: "پاسخ خودکار",
  escalate: "ارجاع به انسان",
  human_only: "فقط پاسخ انسانی",
  none: "بدون اقدام",
};

// ------------------------------------------------------------ escalations
export const URGENCY_LABELS: Record<string, string> = {
  low: "کم",
  normal: "عادی",
  high: "زیاد",
  critical: "بحرانی",
};

export const URGENCY_TONES: Record<string, BadgeTone> = {
  low: "slate",
  normal: "sky",
  high: "orange",
  critical: "red",
};

export const ESCALATION_STATUS_LABELS: Record<string, string> = {
  open: "باز",
  acknowledged: "دیده‌شده",
  resolved: "حل‌شده",
};

export const ESCALATION_STATUS_TONES: Record<string, BadgeTone> = {
  open: "red",
  acknowledged: "amber",
  resolved: "green",
};

// ------------------------------------------------------------------- roles
export const ROLE_LABELS: Record<string, string> = {
  admin: "مدیر سیستم",
  sales_manager: "مدیر فروش",
  employee: "کارشناس فروش",
  technical_reviewer: "بازبین فنی",
  readonly: "فقط مشاهده",
};

// ------------------------------------------------------------- acceptance
export const ACCEPTANCE_STATUS_LABELS: Record<string, string> = {
  untested: "آزمایش‌نشده",
  passed: "قبول",
  failed: "رد",
  unsupported: "پشتیبانی نمی‌شود",
};

export const ACCEPTANCE_STATUS_TONES: Record<string, BadgeTone> = {
  untested: "slate",
  passed: "green",
  failed: "red",
  unsupported: "amber",
};

export const CAPABILITY_LABELS: Record<string, string> = {
  connection: "اتصال واقعی",
  search: "جستجو و دریافت رکورد",
  normalization: "نرمال‌سازی داده",
  dedup: "تشخیص تکراری",
  analysis: "تحلیل AI",
  scoring: "امتیازدهی",
  proposal: "تولید پیشنهاد",
  error_handling: "مدیریت خطا",
  authenticate_account: "احراز هویت حساب",
  submission: "ارسال پیشنهاد",
};

// ------------------------------------------------------------ automation
export const APPROVAL_MODE_LABELS: Record<string, string> = {
  A_manual: "A — تأیید دستی",
  B_conditional_auto: "B — خودکار مشروط",
  C_autonomous: "C — خودمختار",
};

export const TASK_LABELS: Record<string, string> = {
  analyze: "تحلیل",
  score: "امتیازدهی",
  propose: "تولید پیشنهاد",
  classify: "دسته‌بندی",
  converse: "مکالمه",
  followup: "پیگیری",
  quality: "کنترل کیفیت",
};

export const PROVIDER_KIND_LABELS: Record<string, string> = {
  openai_compatible: "سازگار با OpenAI",
  anthropic: "Anthropic",
  gemini: "Gemini",
};

export const HEALTH_LABELS: Record<string, string> = {
  unknown: "نامشخص",
  healthy: "سالم",
  degraded: "نیمه‌سالم",
  down: "قطع",
};

export const HEALTH_TONES: Record<string, BadgeTone> = {
  unknown: "slate",
  healthy: "green",
  degraded: "amber",
  down: "red",
};

export const SERVICE_CATEGORY_LABELS: Record<string, string> = {
  software: "نرم‌افزار",
  design: "طراحی",
  ai: "هوش مصنوعی",
  digital: "دیجیتال",
  infra: "زیرساخت",
  education: "آموزش",
};

export const CAPABILITY_MATCH_LABELS: Record<string, string> = {
  high: "تطابق بالا",
  medium: "تطابق متوسط",
  low: "تطابق پایین",
  none: "بدون تطابق",
};

export const CAPABILITY_MATCH_TONES: Record<string, BadgeTone> = {
  high: "green",
  medium: "lime",
  low: "amber",
  none: "red",
};

// ----------------------------------------------------------- jobs / misc
export const JOB_KIND_LABELS: Record<string, string> = {
  daily_run: "اجرای روزانه",
  source_sync: "همگام‌سازی منبع",
  conversation_check: "بررسی مکالمات",
  followup_scan: "پویش پیگیری",
  health_check: "بررسی سلامت",
};

export const JOB_STATUS_LABELS: Record<string, string> = {
  pending: "در صف",
  running: "در حال اجرا",
  success: "موفق",
  failed: "ناموفق",
};

export const JOB_STATUS_TONES: Record<string, BadgeTone> = {
  pending: "slate",
  running: "sky",
  success: "green",
  failed: "red",
};

export const RUN_KIND_LABELS: Record<string, string> = {
  manual: "دستی",
  scheduled: "زمان‌بندی‌شده",
};

export const REPORT_STATUS_LABELS: Record<string, string> = {
  running: "در حال اجرا",
  success: "موفق",
  partial: "نسبی",
  failed: "ناموفق",
};

export const REPORT_STATUS_TONES: Record<string, BadgeTone> = {
  running: "sky",
  success: "green",
  partial: "amber",
  failed: "red",
};

export const NOTIFICATION_TYPE_LABELS: Record<string, string> = {
  high_value_opportunity: "فرصت با ارزش بالا",
  proposal_submitted: "ارسال پیشنهاد",
  customer_reply: "پاسخ مشتری",
  serious_interest: "علاقه جدی مشتری",
  meeting_requested: "درخواست جلسه",
  negotiation_approval: "تأیید مذاکره",
  connector_down: "قطعی منبع",
  reauth_required: "نیاز به احراز هویت مجدد",
  urgent_task: "وظیفه فوری",
  job_failed: "شکست عملیات",
};

export const AI_ENGINE_LABELS: Record<string, string> = {
  local: "موتور محلی فایا",
  ai: "مدل هوش مصنوعی خارجی",
  auto: "خودکار",
};

export const BUILDER_ENGINE_LABELS: Record<string, string> = {
  local: "فایا ایجنت (سازنده محلی)",
  external: "ایجنت کدنویسی خارجی",
  auto: "خودکار",
};

export const AGENT_BUILDER_STATUS_LABELS: Record<string, string> = {
  ok: "سالم",
  needs_input: "منتظر مقدار کارفرما",
  issue: "دارای اشکال فنی",
};

export const SCORING_WEIGHT_LABELS: Record<string, string> = {
  service_compatibility: "تطابق خدمات",
  technical_feasibility: "امکان‌پذیری فنی",
  business_potential: "پتانسیل تجاری",
  requirement_clarity: "وضوح نیازمندی‌ها",
  budget_attractiveness: "جذابیت بودجه",
  competition_timing: "رقابت و زمان‌بندی",
  credibility: "اعتبار کارفرما",
};

export const OUTCOME_LABELS: Record<string, string> = {
  collected_matched: "ثبت شد (منطبق)",
  collected_unmatched: "ثبت شد (بدون انطباق)",
  duplicate_of_existing: "تکراری با رکورد موجود",
  already_collected: "قبلاً ثبت شده است",
  skipped: "رد شد",
};

// --------------------------------------------------------------- projects (delivery spine)
export const PROJECT_STATUS_LABELS: Record<string, string> = {
  intake: "دریافت",
  briefing: "تهیه بریف",
  in_delivery: "در حال تحویل",
  in_review: "بازبینی",
  delivered: "تحویل‌شده",
  on_hold: "متوقف",
  archived: "بایگانی",
};

export const PROJECT_STATUS_TONES: Record<string, BadgeTone> = {
  intake: "slate",
  briefing: "sky",
  in_delivery: "indigo",
  in_review: "amber",
  delivered: "green",
  on_hold: "orange",
  archived: "slate",
};

export const PROJECT_DELIVERY_MODE_LABELS: Record<string, string> = {
  manual: "دستی",
  agent_dispatch: "ارجاع به ایجنت (به‌زودی)",
};

// ------------------------------------------------------- agent dispatch tasks
export const AGENT_TASK_STATUS_LABELS: Record<string, string> = {
  draft: "پیش‌نویس بریف",
  ready: "آماده ارجاع",
  dispatched: "ارجاع‌شده به ایجنت",
  in_progress: "در حال ساخت",
  review: "در انتظار بازبینی",
  completed: "تکمیل‌شده",
  failed: "ناموفق",
  cancelled: "لغوشده",
};

export const AGENT_TASK_STATUS_TONES: Record<string, BadgeTone> = {
  draft: "slate",
  ready: "sky",
  dispatched: "indigo",
  in_progress: "violet",
  review: "amber",
  completed: "green",
  failed: "red",
  cancelled: "slate",
};

export const INVOICE_STATUS_LABELS: Record<string, string> = {
  draft: "پیش‌نویس",
  sent: "صادرشده",
  partially_paid: "پرداخت جزئی",
  paid: "تسویه‌شده",
  cancelled: "لغوشده",
};

export const INVOICE_STATUS_TONES: Record<string, BadgeTone> = {
  draft: "slate",
  sent: "sky",
  partially_paid: "amber",
  paid: "green",
  cancelled: "rose",
};

