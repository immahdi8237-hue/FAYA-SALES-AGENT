/**
 * کلاینت تایپ‌شده API فایاتک.
 * - توکن از localStorage خوانده و روی همه درخواست‌ها (به‌جز لاگین) ارسال می‌شود.
 * - در صورت خطا، پیام فارسی `detail` بک‌اند استخراج و throw می‌شود.
 * - خطای ۴۰۱ → پاک‌کردن توکن و هدایت به /login.
 */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api";

const TOKEN_KEY = "faya_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window !== "undefined") window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window !== "undefined") window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function extractDetail(data: unknown, fallback: string): string {
  if (typeof data === "string" && data) return data;
  if (data && typeof data === "object") {
    const d = (data as { detail?: unknown }).detail;
    if (typeof d === "string" && d) return d;
    if (Array.isArray(d)) {
      const parts = d
        .map((item) => {
          if (item && typeof item === "object") {
            const msg = (item as { msg?: unknown }).msg;
            if (typeof msg === "string") return msg;
          }
          return String(item);
        })
        .filter(Boolean);
      if (parts.length) return parts.join("؛ ");
    }
    if (typeof d === "object" && d) return fallback;
    const message = (data as { message?: unknown }).message;
    if (typeof message === "string" && message) return message;
  }
  return fallback;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  auth?: boolean;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, query, auth = true } = opts;
  const url = new URL(`${API_BASE}${path}`);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
    }
  }
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth) {
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(url.toString(), {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "اتصال به سرور برقرار نشد. از در حال اجرا بودن بک‌اند مطمئن شوید.");
  }

  if (res.status === 401 && auth) {
    clearToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.assign("/login");
    }
    throw new ApiError(401, "نشست شما منقضی شده است؛ لطفاً دوباره وارد شوید.");
  }

  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!res.ok) {
    throw new ApiError(res.status, extractDetail(data, `خطای سرور (${res.status})`));
  }
  return data as T;
}

/** دریافت فایل با هم احراز هویت (برای خروجی‌های سازنده محلی که لینک مستقیم ندارند). */
export async function downloadBlob(path: string, query?: Record<string, string | number | undefined>): Promise<Blob> {
  const url = new URL(`${API_BASE}${path}`);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== "") url.searchParams.set(k, String(v));
    }
  }
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(url.toString(), { headers });
  } catch {
    throw new ApiError(0, "اتصال به سرور برقرار نشد. از در حال اجرا بودن بک‌اند مطمئن شوید.");
  }
  if (res.status === 401) {
    clearToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.assign("/login");
    }
    throw new ApiError(401, "نشست شما منقضی شده است؛ لطفاً دوباره وارد شوید.");
  }
  if (!res.ok) {
    throw new ApiError(res.status, `دریافت فایل ناموفق بود (${res.status})`);
  }
  return res.blob();
}

// ==========================================================================
//  Types — بر اساس شکل واقعی پاسخ‌های بک‌اند (backend/app/api/*)
// ==========================================================================

export type Role = "admin" | "sales_manager" | "employee" | "technical_reviewer" | "readonly";

export interface UserOut {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: Role | string;
  is_active: boolean;
  expertise: string[];
  notification_prefs: Record<string, string>;
  signup_status?: string;
  review_note?: string;
}

export interface PendingSignup {
  id: number;
  username: string;
  email: string;
  full_name: string;
  created_at: string | null;
}

export interface ProjectDeliverable {
  title: string;
  note?: string;
}

export interface ProjectMilestone {
  title: string;
  due?: string;
  status?: string; // pending | done
}

export interface ProjectSummary {
  id: number;
  code: string;
  title: string;
  status: string;
  delivery_mode: string;
  currency: string;
  price: number | null;
  deliverable_count: number;
  milestone_count: number;
  milestones_done: number;
  owner: { id: number; name: string } | null;
  opportunity_id: number | null;
  created_at: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  summary: string;
  deliverables: ProjectDeliverable[];
  milestones: ProjectMilestone[];
  notes: string;
  proposal_id: number | null;
  customer_id: number | null;
  customer_name: string;
  delivered_at: string | null;
  delivery_note: string;
  delivery_task_id: number | null;
  completed_task_count: number;
  invoiced_total: number;
  paid_total: number;
  outstanding_total: number;
  invoice_count: number;
  updated_at: string | null;
}

export interface AgentTaskPayload {
  project_id: number;
  project_code: string;
  title: string;
  summary: string;
  price: number | null;
  currency: string;
  deliverables: ProjectDeliverable[];
  milestones: ProjectMilestone[];
  customer_name: string;
  opportunity_id: number | null;
  proposal_id: number | null;
  technologies: string[];
  category: string;
  owner: string;
}

export interface AgentOutput {
  title: string;
  url?: string;
  note?: string;
}

export interface AgentProgressEntry {
  at: string;
  by: string;
  note: string;
}

export interface AgentPendingParam {
  key: string;
  label_fa: string;
  question_fa: string;
}

export interface AgentArtifact {
  path: string;
  bytes: number;
  markers: number;
  status: string; // ok | needs_input | issue
}

export interface AgentValidationCounts {
  total: number;
  ok: number;
  needs_input: number;
  issue: number;
}

export interface AgentBuilderInfo {
  branch_label: string;
  pending_parameters: AgentPendingParam[];
  artifact_count: number;
  validation: { counts?: AgentValidationCounts; clean?: boolean; planned_missing?: string[]; issues?: Array<{ path: string; issues: string[] }> };
}

export interface AgentTask {
  id: number;
  code: string;
  project_id: number | null;
  title: string;
  status: string; // draft | ready | dispatched | in_progress | review | completed | failed | cancelled
  agent_kind: string;
  brief: string;
  payload: AgentTaskPayload;
  adapter_available: boolean;
  created_by: { id: number; name: string } | null;
  approved_by: { id: number; name: string } | null;
  approved_at: string | null;
  dispatched_at: string | null;
  completed_at: string | null;
  result_summary: string;
  result_ref: string;
  error: string;
  outputs: AgentOutput[];
  progress_log: AgentProgressEntry[];
  builder?: AgentBuilderInfo;
  created_at: string | null;
}

export interface PaymentRecord {
  id: number;
  amount: number;
  method: string;
  reference: string;
  note: string;
  paid_at: string | null;
}

export interface Invoice {
  id: number;
  code: string;
  project_id: number;
  project_title: string;
  customer_id: number | null;
  title: string;
  amount: number;
  currency: string;
  status: string; // draft | sent | partially_paid | paid | cancelled
  paid_amount: number;
  outstanding: number;
  is_overdue: boolean;
  issued_at: string | null;
  due_at: string | null;
  paid_at: string | null;
  note: string;
  payment_count: number;
  created_at: string | null;
  payments?: PaymentRecord[];
}

export interface RevenueSummary {
  invoiced_total: number;
  paid_total: number;
  outstanding_total: number;
  collection_rate: number;
  invoice_count: number;
  open_count: number;
  overdue_count: number;
  by_status: Record<string, number>;
  paid_by_month: { month: string; amount: number }[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserOut;
}

// ---------------------------------------------------------------- dashboard
export interface ConnectorHealth {
  key: string;
  name_fa: string;
  status: string;
  last_sync_at: string | null;
  last_error: string;
  opportunities: number;
}

export interface DashboardStats {
  total_opportunities: number;
  new_today: number;
  duplicates: number;
  qualified_leads: number;
  high_priority: number;
  proposals_generated: number;
  proposals_awaiting_approval: number;
  proposals_submitted: number;
  submission_failures: number;
  customer_replies_today: number;
  active_negotiations: number;
  won_projects: number;
  lost_projects: number;
  open_escalations: number;
  estimated_pipeline_value_irr: number;
  won_value_irr: number;
  ai_usage_today: {
    prompt_tokens: number;
    completion_tokens: number;
    estimated_cost_usd: number;
    calls: number;
  };
  connector_health: ConnectorHealth[];
}

export interface FunnelReport {
  days: number;
  funnel: {
    discovered: number;
    qualified: number;
    proposals_generated: number;
    proposals_submitted: number;
    customer_replied: number;
    negotiation: number;
    meeting: number;
    won: number;
    lost: number;
  };
  conversion: {
    discovery_to_qualified_pct: number;
    qualified_to_proposal_pct: number;
    proposal_to_submission_pct: number;
    submission_to_reply_pct: number;
    reply_to_won_pct: number;
  };
  stages: Record<string, number>;
}

export interface SourceConversion {
  source: string;
  name_fa: string;
  discovered: number;
  qualified: number;
  submitted: number;
  won: number;
  qualification_rate_pct: number;
}

export interface LostReason {
  reason: string;
  count: number;
}

export interface TeamPerformance {
  user_id: number;
  username: string;
  full_name: string;
  role: string;
  owned: number;
  won: number;
  escalations_resolved: number;
}

// ------------------------------------------------------------------ reports
export interface ReportListItem {
  id: number;
  run_kind: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  stats: Record<string, number | null>;
  error_count: number;
}

export interface ReportDetail {
  id: number;
  run_kind: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  stats: Record<string, unknown>;
  per_source: Array<Record<string, unknown>>;
  search_profiles_used: Array<Record<string, unknown> | string>;
  opportunities: Array<Record<string, unknown>>;
  proposals: Array<Record<string, unknown>>;
  submissions: Array<Record<string, unknown>>;
  new_responses: Array<Record<string, unknown>>;
  escalations: Array<Record<string, unknown>>;
  errors: unknown[];
  recommendations_fa: string[];
}

// ------------------------------------------------------------ opportunities
export interface OppBudget {
  min: number | null;
  max: number | null;
  currency: string;
}

export interface OpportunityListItem {
  id: number;
  title: string;
  description_excerpt: string;
  url: string;
  source: { key: string; name_fa: string };
  score: number | null;
  priority: string;
  stage: string;
  is_duplicate: boolean;
  duplicate_of_id: number | null;
  budget: OppBudget;
  category: string;
  skills: string[];
  proposal_count: number | null;
  published_at: string | null;
  collected_at: string | null;
  match_reason: string;
  tags: string[];
  owner: { id: number; name: string } | null;
  proposal_status: string | null;
  proposal_id: number | null;
}

export interface OpportunityList {
  total: number;
  page: number;
  page_size: number;
  items: OpportunityListItem[];
}

export interface AnalysisOut {
  id: number;
  model: string;
  summary_fa: string;
  real_need_fa: string;
  business_problem_fa: string;
  proposed_solution_fa: string;
  matched_services: string[];
  technologies: string[];
  capability_match: string;
  ambiguities: string[];
  risks: string[];
  upsell_opportunities: string[];
  entry_strategy_fa: string;
  worth_pursuing: boolean;
  confidence: number;
  assumptions: string[];
  created_at: string | null;
}

export interface ScoreDimension {
  key: string;
  label_fa: string;
  weight: number;
  score: number;
  earned: number;
  explanation_fa: string;
}

export interface LeadScoreOut {
  id: number;
  total_score: number;
  classification: string;
  dimensions: ScoreDimension[];
  explanation_fa: string;
  scored_by: string;
  created_at: string | null;
}

export interface ProposalOut {
  id: number;
  style: string;
  content: string;
  status: string;
  char_limit: number | null;
  budget_field: string;
  duration_field: string;
  validation_passed: boolean | null;
  validation_issues: string[];
  model: string;
  created_at: string | null;
}

export interface SubmissionOut {
  id: number;
  status: string;
  mode: string;
  submitted_at: string | null;
  external_ref: string;
  result_url: string;
  error_detail: string;
}

export interface OpportunityDetail extends OpportunityListItem {
  description_raw: string;
  external_ref: string;
  external_status: string;
  deadline: string | null;
  raw_data_keys: string[];
  customer: { id: number; name: string; url: string } | null;
  duplicate_candidates: Array<{ opportunity_id: number; similarity: number; reason: string }>;
  extra_source_links: Array<{
    source_id: number;
    url: string;
    external_ref: string;
    collected_at: string | null;
  }>;
  analyses: AnalysisOut[];
  lead_scores: LeadScoreOut[];
  proposals: ProposalOut[];
  submissions: SubmissionOut[];
  tasks: Array<{ id: number; title: string; due_at: string | null; status: string }>;
  activity: Array<{
    id: number;
    action: string;
    note: string;
    detail: Record<string, unknown>;
    created_at: string | null;
  }>;
}

// ------------------------------------------------------------------ sources
export interface AccountOut {
  id: number;
  label: string;
  account_ref: string;
  auth_method: string;
  status: string;
  expires_at: string | null;
  last_checked_at: string | null;
  last_error: string;
}

export interface SourceOut {
  id: number;
  key: string;
  name: string;
  name_fa: string;
  integration_kind: string;
  base_url: string;
  is_enabled: boolean;
  status: string;
  config: Record<string, unknown>;
  capabilities: Record<string, unknown>;
  verified_capabilities: Record<string, unknown>;
  schedule_minutes: number | null;
  max_items_per_cycle: number;
  rate_limit_per_minute: number;
  last_sync_at: string | null;
  last_error: string;
  compliance_notes: string;
  accounts: AccountOut[];
}

export interface AcceptanceRecord {
  id: number;
  source_id: number;
  capability: string;
  status: string;
  tested_at: string | null;
  evidence: Record<string, unknown>;
  notes: string;
}

export interface AcceptanceRunReport {
  source: string;
  started_at: string;
  gates: Array<{ gate: string; status: string; error?: string; [k: string]: unknown }>;
  evidence?: Record<string, unknown>;
  result?: string;
}

export interface SyncSummary {
  source: string;
  started_at: string;
  collected: number;
  duplicates: number;
  unmatched: number;
  errors: string[];
}

// ------------------------------------------------------------ conversations
export interface ConversationListItem {
  id: number;
  source: { key: string; name_fa: string };
  opportunity: { id: number; title: string; score: number | null } | null;
  negotiation_stage: string;
  human_takeover: boolean;
  ai_enabled: boolean;
  assigned_to: { id: number; name: string } | null;
  last_message: {
    direction: string;
    content: string;
    sent_at: string | null;
    intent: string;
  } | null;
  last_message_at: string | null;
  pending_questions: string[];
  status: string;
}

export interface ConversationList {
  total: number;
  items: ConversationListItem[];
}

export interface MessageOut {
  id: number;
  direction: "inbound" | "outbound_ai" | "outbound_human" | "draft_ai" | string;
  author_label: string;
  content: string;
  intent: string;
  intent_confidence: number;
  suggested_action: string;
  status: string;
  sent_at: string | null;
  created_at: string | null;
}

export interface ConversationDetail extends ConversationListItem {
  external_ref: string;
  messages: MessageOut[];
  opportunity_context: {
    id: number;
    title: string;
    description: string;
    url: string;
    score: number | null;
    stage: string;
  } | null;
  escalations: Array<{
    id: number;
    reason: string;
    urgency: string;
    status: string;
    suggested_response: string;
    created_at: string | null;
  }>;
}

export interface EscalationOut {
  id: number;
  reason: string;
  reason_fa: string;
  urgency: string;
  status: string;
  payload: Record<string, unknown>;
  suggested_response: string;
  recommended_action_fa: string;
  opportunity: { id: number; title: string; score: number | null; url: string } | null;
  conversation_id: number | null;
  assigned_to: number | null;
  created_at: string | null;
}

// ---------------------------------------------------------------- campaigns
export interface SearchProfileOut {
  id: number;
  name: string;
  service_category: string;
  is_active: boolean;
  priority: number;
  semantic_enabled: boolean;
  exact_match_only: boolean;
  languages: string[];
  industries: string[];
  source_keys: string[];
  min_budget: number | null;
  project_types: string[];
  include_keywords: string[];
  exclude_keywords: string[];
  synonyms: string[];
}

export interface ProfileIn {
  name: string;
  service_category?: string;
  is_active?: boolean;
  priority?: number;
  semantic_enabled?: boolean;
  exact_match_only?: boolean;
  languages?: string[];
  industries?: string[];
  source_keys?: string[];
  min_budget?: number | null;
  project_types?: string[];
  include_keywords?: string[];
  exclude_keywords?: string[];
  synonyms?: string[];
}

// ----------------------------------------------------------------- pipeline
export interface StageOut {
  id: number;
  key: string;
  name_fa: string;
  order: number;
  is_won: boolean;
  is_lost: boolean;
  is_system: boolean;
}

export interface BoardColumn {
  key: string;
  name_fa: string;
  is_won: boolean;
  is_lost: boolean;
  items: Array<{
    id: number;
    title: string;
    score: number | null;
    priority: string;
    url: string;
    owner: string | null;
  }>;
}

export interface AssignmentItem {
  id: number;
  title: string;
  score: number | null;
  stage: string;
  follow_up_at: string | null;
}

// -------------------------------------------------------------------- admin
export interface ServiceOut {
  id: number;
  category: string;
  name_fa: string;
  name_en: string;
  description: string;
  related_services: string[];
  is_active: boolean;
}

export interface PortfolioOut {
  id: number;
  title: string;
  description: string;
  url: string;
  verified: boolean;
}

export interface CompanyProfileOut {
  id: number;
  legal_name: string;
  brand_name: string;
  brand_name_fa: string;
  description: string;
  communication_identity: string;
  approved_statements: string[];
  contact_info: Record<string, unknown>;
  pricing_policy: Record<string, unknown>;
  team_info: unknown[];
  services: ServiceOut[];
  portfolio: PortfolioOut[];
}

export interface ProviderOut {
  id: number;
  name: string;
  kind: string;
  base_url: string;
  is_enabled: boolean;
  has_key: boolean;
  health_status: string;
  last_checked_at: string | null;
  last_error: string;
}

export interface CodingAgentOut {
  id: number;
  agent_key: string;
  display_name: string;
  base_url: string;
  dispatch_path: string;
  health_path: string;
  timeout_seconds: number;
  is_enabled: boolean;
  has_token: boolean;
  is_usable: boolean;
  health_status: string;
  last_checked_at: string | null;
  last_error: string;
  last_dispatch_ref: string;
}
export interface ModelOut {
  id: number;
  provider_id: number;
  model_name: string;
  task: string;
  priority: number;
  is_fallback: boolean;
  max_tokens: number;
  temperature: number;
  cost_per_1k_input: number;
  cost_per_1k_output: number;
  is_enabled: boolean;
}

export interface PolicyOut {
  id: number;
  scope: string;
  scope_ref: string;
  approval_mode: string;
  auto_submit_enabled: boolean;
  min_score_auto_submit: number;
  max_auto_submits_per_day: number;
  auto_reply_intents: string[];
  conversation_auto_enabled: boolean;
  followup_enabled: boolean;
  followup_intervals_hours: number[];
  max_followups: number;
  daily_action_limits: Record<string, unknown>;
  is_active: boolean;
}

export interface SettingsOut {
  scoring_weights: Record<string, number>;
  daily_run: { hour: number; minute: number; enabled: boolean };
  telegram_bot: { enabled: boolean; chat_id: string; has_token: boolean };
  engine?: { ai_engine: string; builder_engine: string };
}

export interface BrandingOut {
  company_name: string;
  tagline: string;
  login_title: string;
  login_tagline: string;
  logo_url: string;
}

export interface AuditLogOut {
  id: number;
  action: string;
  entity_type: string;
  entity_id: number | null;
  user: string | null;
  created_at: string | null;
  detail: Record<string, unknown>;
}

export interface UsageSummary {
  days: number;
  by_task: Array<{
    task: string;
    agent: string;
    prompt_tokens: number;
    completion_tokens: number;
    estimated_cost: number;
    calls: number;
  }>;
  total_cost: number;
  total_calls: number;
}

// --------------------------------------------------------------- operations
export interface OperationsStatus {
  scheduler_jobs: Array<{ id: string; name: string; next_run: string; trigger: string }>;
  scheduler_enabled: boolean;
  daily_run_schedule: { hour: number | null; minute: number | null; enabled: boolean };
  daily_run_in_progress: boolean;
  daily_run_job_id: number | null;
}

export interface JobOut {
  id: number;
  kind: string;
  status: string;
  attempts: number;
  lock_key: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_error: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
}

// ------------------------------------------------------------ notifications
export interface NotificationOut {
  id: number;
  channel: string;
  type: string;
  title: string;
  body: string;
  link: string;
  urgency: string;
  status: string;
  created_at: string | null;
  sent_at: string | null;
}

export interface NotificationList {
  total: number;
  items: NotificationOut[];
}

export interface NotificationPrefs {
  inapp: string;
  email: string;
  telegram: string;
}

// ---------------------------------------------------------------- marketing
export interface MarketingChannelOut {
  id: number;
  key: string;
  name: string;
  name_fa: string;
  integration_kind: string;
  is_enabled: boolean;
  status: string;
  config: Record<string, unknown>;
  verified_capabilities: Record<string, unknown>;
  max_items_per_day: number;
  has_credentials: boolean;
  credential_hint: string;
  last_publish_at: string | null;
  last_error: string;
}

export interface MarketingCampaignOut {
  id: number;
  name: string;
  objective: string;
  status: string;
  theme: string;
  services: string[];
  channels: string[];
  audience: Record<string, unknown>;
  cadence_days: number;
  goal_pieces: number;
  goal_leads: number;
  budget: number | null;
  currency: string;
  auto_publish: boolean;
  created_from: string;
  tags: string[];
  start_at: string | null;
  end_at: string | null;
  pieces_produced: number;
}

export interface MarketingCampaignIn {
  name: string;
  objective?: string;
  status?: string;
  theme?: string;
  services?: string[];
  channels?: string[];
  audience?: Record<string, unknown>;
  cadence_days?: number;
  goal_pieces?: number;
  goal_leads?: number;
  budget?: number | null;
  currency?: string;
  auto_publish?: boolean;
  start_at?: string | null;
  end_at?: string | null;
  tags?: string[];
}

export interface ContentPieceOut {
  id: number;
  campaign_id: number | null;
  channel_key: string;
  kind: string;
  title: string;
  body: string;
  hashtags: string[];
  cta: string;
  angle: string;
  status: string;
  engine: string;
  model: string;
  validation: Record<string, unknown>;
  scheduled_at: string | null;
  published_at: string | null;
  created_at: string | null;
}

export interface DistributionOut {
  distribution_id: number;
  status: string;
  external_url: string;
  error_detail: string;
  content_status: string;
}

export interface CalendarSlotRow {
  id: number;
  campaign_id: number;
  campaign_name: string;
  channel_key: string;
  slot_date: string;
  angle: string;
  status: string;
  note: string;
  content_piece_id: number | null;
  piece_title: string;
  piece_status: string;
}

export interface CalendarView {
  from: string;
  to: string;
  counts: Record<string, number>;
  slots: CalendarSlotRow[];
}

export interface AnglePerf {
  angle: string;
  impressions: number;
  clicks: number;
  engagements: number;
  leads: number;
  mqls: number;
  samples: number;
  ctr_pct: number;
  score: number;
}

export interface CampaignReport {
  campaign: {
    id: number; name: string; objective: string; status: string;
    goal_pieces: number; goal_leads: number; cadence_days: number; auto_publish: boolean;
  };
  funnel: Record<string, number>;
  engagement: { impressions: number; clicks: number; engagements: number; leads: number; mqls: number; ctr_pct: number };
  angles: AnglePerf[];
  channels: { channel: string; pieces: number; published: number }[];
  calendar: { window_days: number; counts: Record<string, number>; next_slot_at: string | null };
  progress: { pieces_produced: number; goal_pieces: number; remaining_pieces: number; leads: number; goal_leads: number };
  recommendations: { level: string; text: string }[];
  generated_at: string;
}

export interface ReportsSummary {
  campaigns: {
    id: number; name: string; objective: string; status: string;
    pieces_total: number; awaiting_approval: number; published: number; goal_pieces: number;
  }[];
  angles: AnglePerf[];
  engagement: { impressions: number; clicks: number; engagements: number; leads: number; mqls: number; ctr_pct: number };
  generated_at: string;
}

export interface MetricImportResult {
  accepted: number;
  rejected: number;
  errors: { row: number; reason: string }[];
  dry_run: boolean;
  sample: Record<string, string | number>[];
}

export interface PostingWindow {
  channel_key: string;
  weekday: number;
  weekday_fa: string;
  hour: number;
  hour_label: string;
  pieces: number;
  engagements: number;
  leads: number;
  impressions: number;
  weight: number;
}

export interface PublishPackCheck {
  label: string;
  ok: boolean;
  kind: "auto" | "manual";
  hint: string;
}

export interface PublishPackMedia {
  label: string;
  ratio: string;
  px: string;
  note: string;
}

export interface PublishPack {
  piece_id: number;
  channel_key: string;
  channel: string;
  surface: string;
  status: string;
  angle: string;
  limits: {
    caption_hard: number;
    caption_target: number;
    min_chars: number;
    hook_limit: number;
    hashtag_min: number;
    hashtag_max: number;
    hashtag_recommend: number;
    emoji: string;
  };
  counts: {
    body_chars: number;
    caption_chars: number;
    hashtags: number;
    hook_chars: number;
    over_target: boolean;
    over_hard: boolean;
  };
  caption: string;
  hashtags_line: string;
  copy_text: string;
  first_comment: string;
  link: { url: string; utm: Record<string, string> };
  media: PublishPackMedia[];
  alt_text: string;
  hook_variants: string[];
  checklist: PublishPackCheck[];
  auto_ready: boolean;
  open_auto_issues: string[];
  manual_steps: string[];
  best_time: PostingWindow | null;
  best_time_note: string;
  seo: Record<string, string>;
  email: Record<string, string | number>;
  link_note: string;
}

export interface TimingInsights {
  has_data: boolean;
  timezone: string;
  min_pieces: number;
  windows: PostingWindow[];
  channels: { channel_key: string; best: PostingWindow }[];
  note: string;
}

export interface ContentIdeaRow {
  id: number;
  title: string;
  summary: string;
  source: string;
  source_ref: string;
  category: string;
  channel_key: string;
  campaign_id: number | null;
  status: string;
  priority: number;
  tags: string[];
  created_at: string | null;
}

export interface IdeaList {
  counts: { new: number; queued: number; used: number; dismissed: number; total: number };
  ideas: ContentIdeaRow[];
}

export interface IdeaScanResult {
  created: { opportunity: number; keyword: number };
  skipped_existing: { opportunity: number; keyword: number };
  since_days: number;
}

export interface DigestStats {
  window_days: number;
  produced: number;
  published: number;
  awaiting_approval: number;
  impressions: number;
  clicks: number;
  engagements: number;
  leads: number;
  mqls: number;
  upcoming_slots: number;
  new_ideas: number;
  top_angle: string | null;
  best_window: PostingWindow | null;
  generated_at: string;
}

export interface DigestPreview {
  title: string;
  body: string;
  stats: DigestStats;
}

export interface DigestSendResult extends DigestPreview {
  sent: number;
  roles: string[];
  preview: string;
}

export interface SchedulerItem {
  piece_id: number;
  title: string;
  campaign_id: number | null;
  channel_key: string;
  status: "proposed" | "beyond_horizon";
  when: string | null;
  basis: "timing" | "fallback";
  window?: PostingWindow;
}

export interface SchedulerPreview {
  from: string;
  to: string;
  timezone: string;
  counts: { proposed: number; beyond_horizon: number };
  items: SchedulerItem[];
}

export interface SchedulerPlanResult {
  scheduled: number;
  skipped_beyond_horizon: number;
  errors: number;
  scheduled_ids: number[];
  basis_counts: { timing: number; fallback: number };
}

export interface SchedulerStatus {
  pending_count: number;
  pending: Array<{ piece_id: number; title: string; campaign_id: number | null; campaign_name: string; channel_key: string; has_window: boolean }>;
  channels: Array<{ channel_key: string; best: PostingWindow }>;
  has_timing_data: boolean;
  timezone: string;
}

export interface HealthBlocker {
  code: string;
  severity: "critical" | "high" | "medium" | "low";
  severity_fa: string;
  count: number;
  title: string;
  detail: string;
  action: string;
  link: string;
}

export interface HealthSummary {
  healthy: boolean;
  score: number;
  level: string;
  blocker_count: number;
  blockers: HealthBlocker[];
  counts: {
    awaiting_approval: number; scheduled: number; published: number;
    active_campaigns: number; new_ideas: number;
  };
  generated_at: string;
}

export interface HealthNudgeResult {
  notified: number;
  blockers: string[];
  roles: string[];
}

export interface ScoreRow {
  piece_id: number;
  title: string;
  campaign_id: number | null;
  channel_key: string;
  angle: string;
  engine: string;
  status: string;
  published_at: string | null;
  impressions: number;
  clicks: number;
  engagements: number;
  leads: number;
  mqls: number;
  samples: number;
  score: number;
  ctr_pct: number;
  engagement_rate_pct: number;
  leads_per_1k: number;
}

export interface ChannelRoiRow {
  channel_key: string;
  pieces_measured: number;
  impressions: number;
  clicks: number;
  engagements: number;
  leads: number;
  mqls: number;
  score: number;
  ctr_pct: number;
  engagement_rate_pct: number;
  leads_per_1k: number;
}

export interface PerformanceInsights {
  has_data: boolean;
  scored_pieces: number;
  unmeasured_published: number;
  winners: ScoreRow[];
  losers: ScoreRow[];
  channels: ChannelRoiRow[];
  recommendations: Array<{ level: string; text: string }>;
  generated_at: string;
}

export interface TrackedLink {
  piece_id: number;
  title: string;
  channel_key: string;
  status: string;
  angle: string;
  url: string;
  utm: Record<string, string>;
}

export interface CampaignLinks {
  campaign_id: number;
  campaign_name: string;
  base: string;
  target: string;
  links: TrackedLink[];
}

export interface IdeaScoreResult {
  updated: { opportunity: number; keyword: number };
}

export interface IdeaAutoQueueResult {
  queued: number[];
  count: number;
}

export interface EscalateResult {
  pending: number;
  oldest_days: number;
  reminded: number;
  escalated: number;
}

export interface NurtureSequenceOut {
  id: number;
  name: string;
  goal: string;
  channel_key: string;
  steps: Array<Record<string, unknown>>;
  is_active: boolean;
  stop_on_reply: boolean;
  enrollments: number;
}

export interface MarketingAnalytics {
  campaigns_total: number;
  campaigns_active: number;
  funnel: Record<string, number>;
  engagement: {
    impressions: number;
    clicks: number;
    engagements: number;
    leads: number;
    mqls: number;
    ctr_pct: number;
  };
  channels: Array<{ channel: string; pieces: number; published: number }>;
  nurture: Record<string, number>;
}

export interface CampaignLeaderRow {
  id: number;
  name: string;
  objective: string;
  status: string;
  published: number;
  awaiting_approval: number;
  leads: number;
  mqls: number;
  impressions: number;
}

export interface PublishAttemptIn {
  // none — publish is by path id
}

// ==========================================================================
//  Resource helpers
// ==========================================================================

export const api = {
  auth: {
    login: (username: string, password: string) =>
      request<LoginResponse>("/auth/login", {
        method: "POST",
        body: { username, password },
        auth: false,
      }),
    register: (body: {
      username: string;
      email: string;
      password: string;
      full_name?: string;
    }) =>
      request<{ ok: boolean; message: string }>("/auth/register", {
        method: "POST",
        body,
        auth: false,
      }),
    forgotPassword: (identifier: string) =>
      request<{ ok: boolean; message: string }>("/auth/forgot-password", {
        method: "POST",
        body: { identifier },
        auth: false,
      }),
    me: () => request<UserOut>("/auth/me"),
    listUsers: () => request<UserOut[]>("/auth/users"),
    createUser: (body: {
      username: string;
      email: string;
      password: string;
      full_name?: string;
      role?: string;
      expertise?: string[];
    }) => request<UserOut>("/auth/users", { method: "POST", body }),
    updateUser: (
      id: number,
      body: {
        full_name?: string;
        role?: string;
        is_active?: boolean;
        expertise?: string[];
        password?: string;
        notification_prefs?: Record<string, string>;
      }
    ) => request<UserOut>(`/auth/users/${id}`, { method: "PATCH", body }),
    listPendingSignups: () => request<PendingSignup[]>("/auth/users/pending"),
    approveSignup: (id: number) =>
      request<UserOut>(`/auth/users/${id}/approve`, { method: "POST" }),
    rejectSignup: (id: number, reason = "") =>
      request<UserOut>(`/auth/users/${id}/reject`, { method: "POST", body: { reason } }),
  },

  projects: {
    list: (status?: string) =>
      request<ProjectSummary[]>("/projects", { query: status ? { status } : undefined }),
    get: (id: number) => request<ProjectDetail>(`/projects/${id}`),
    create: (body: {
      title: string;
      summary?: string;
      customer_id?: number | null;
      opportunity_id?: number | null;
      price?: number | null;
      currency?: string;
      deliverables?: ProjectDeliverable[];
      milestones?: ProjectMilestone[];
      owner_id?: number | null;
      notes?: string;
    }) => request<ProjectDetail>("/projects", { method: "POST", body }),
    createFromOpportunity: (body: {
      opportunity_id: number;
      title?: string;
      summary?: string;
      price?: number | null;
      owner_id?: number | null;
      deliverables?: ProjectDeliverable[];
      milestones?: ProjectMilestone[];
      notes?: string;
    }) => request<ProjectDetail>("/projects/from-opportunity", { method: "POST", body }),
    update: (
      id: number,
      body: {
        title?: string;
        summary?: string;
        customer_id?: number | null;
        price?: number | null;
        currency?: string;
        deliverables?: ProjectDeliverable[];
        milestones?: ProjectMilestone[];
        owner_id?: number | null;
        notes?: string;
      }
    ) => request<ProjectDetail>(`/projects/${id}`, { method: "PATCH", body }),
    advance: (id: number, to?: string) =>
      request<ProjectDetail>(`/projects/${id}/advance`, { method: "POST", body: to ? { to } : {} }),
    archive: (id: number) => request<{ ok: boolean }>(`/projects/${id}`, { method: "DELETE" }),
    deliver: (id: number, body: { message?: string; agent_task_id?: number | null }) =>
      request<ProjectDetail>(`/projects/${id}/deliver`, { method: "POST", body }),
  },

  agentTasks: {
    list: (projectId?: number, status?: string) =>
      request<AgentTask[]>("/agent-tasks", {
        query: {
          ...(projectId != null ? { project_id: projectId } : {}),
          ...(status ? { status } : {}),
        },
      }),
    get: (id: number) => request<AgentTask>(`/agent-tasks/${id}`),
    createFromProject: (projectId: number) =>
      request<AgentTask>(`/agent-tasks/from-project/${projectId}`, { method: "POST" }),
    approve: (id: number) => request<AgentTask>(`/agent-tasks/${id}/approve`, { method: "POST" }),
    dispatch: (id: number) => request<AgentTask>(`/agent-tasks/${id}/dispatch`, { method: "POST" }),
    cancel: (id: number) => request<AgentTask>(`/agent-tasks/${id}/cancel`, { method: "POST" }),
    start: (id: number, note = "") =>
      request<AgentTask>(`/agent-tasks/${id}/start`, { method: "POST", body: { note } }),
    submit: (id: number, body: { result_summary?: string; outputs: AgentOutput[]; note?: string }) =>
      request<AgentTask>(`/agent-tasks/${id}/submit`, { method: "POST", body }),
    accept: (id: number, note = "") =>
      request<AgentTask>(`/agent-tasks/${id}/accept`, { method: "POST", body: { note } }),
    rework: (id: number, reason: string) =>
      request<AgentTask>(`/agent-tasks/${id}/rework`, { method: "POST", body: { reason } }),
    build: (id: number) => request<AgentTask>(`/agent-tasks/${id}/build`, { method: "POST" }),
    artifacts: (id: number) =>
      request<{ files: AgentArtifact[]; manifest: Record<string, unknown> }>(`/agent-tasks/${id}/artifacts`),
    downloadFile: (id: number, path: string) =>
      downloadBlob(`/agent-tasks/${id}/artifacts/download`, { path }),
  },

  invoices: {
    list: (projectId?: number, status?: string, overdue = false) =>
      request<Invoice[]>("/invoices", {
        query: {
          ...(projectId != null ? { project_id: projectId } : {}),
          ...(status ? { status } : {}),
          ...(overdue ? { overdue: true } : {}),
        },
      }),
    summary: () => request<RevenueSummary>("/invoices/summary"),
    get: (id: number) => request<Invoice>(`/invoices/${id}`),
    create: (body: { project_id: number; title?: string; amount?: number; currency?: string; due?: string; note?: string }) =>
      request<Invoice>("/invoices", { method: "POST", body }),
    update: (id: number, body: { title?: string; amount?: number; currency?: string; due?: string; note?: string }) =>
      request<Invoice>(`/invoices/${id}`, { method: "PATCH", body }),
    send: (id: number) => request<Invoice>(`/invoices/${id}/send`, { method: "POST" }),
    pay: (id: number, body: { amount: number; method?: string; reference?: string; note?: string; paid_at?: string }) =>
      request<Invoice>(`/invoices/${id}/payments`, { method: "POST", body }),
    removePayment: (invoiceId: number, paymentId: number) =>
      request<Invoice>(`/invoices/${invoiceId}/payments/${paymentId}`, { method: "DELETE" }),
    cancel: (id: number) => request<Invoice>(`/invoices/${id}/cancel`, { method: "POST" }),
  },

  // public, unauthenticated — used by the login screen and app shell before auth
  branding: {
    get: () => request<BrandingOut>("/branding", { auth: false }),
  },

  dashboard: {
    stats: () => request<DashboardStats>("/dashboard/stats"),
    funnel: (days = 90) => request<FunnelReport>("/dashboard/funnel", { query: { days } }),
    sourceConversion: (days = 90) =>
      request<SourceConversion[]>("/dashboard/source-conversion", { query: { days } }),
    lostReasons: () => request<LostReason[]>("/dashboard/lost-reasons"),
    teamPerformance: (days = 90) =>
      request<TeamPerformance[]>("/dashboard/team-performance", { query: { days } }),
  },

  reports: {
    list: (limit = 30) => request<ReportListItem[]>("/reports", { query: { limit } }),
    get: (id: number | string) => request<ReportDetail>(`/reports/${id}`),
  },

  opportunities: {
    list: (params: {
      q?: string;
      source?: string;
      stage?: string;
      priority?: string;
      min_score?: number;
      include_duplicates?: boolean;
      include_unmatched?: boolean;
      owner_id?: number;
      page?: number;
      page_size?: number;
    }) => request<OpportunityList>("/opportunities", { query: params as Record<string, string | number | boolean> }),
    get: (id: number | string) => request<OpportunityDetail>(`/opportunities/${id}`),
    moveStage: (id: number, stage: string, lost_reason = "", note = "") =>
      request<{ id: number; stage: string }>(`/opportunities/${id}/stage`, {
        method: "POST",
        body: { stage, lost_reason, note },
      }),
    addNote: (id: number, note: string) =>
      request<{ ok: boolean }>(`/opportunities/${id}/notes`, { method: "POST", body: { note } }),
    addTask: (id: number, title: string, description = "", due_at?: string | null) =>
      request<{ id: number }>(`/opportunities/${id}/tasks`, {
        method: "POST",
        body: { title, description, due_at: due_at ?? null },
      }),
    merge: (keep_id: number, merge_ids: number[]) =>
      request<{ ok: boolean }>("/opportunities/merge", { method: "POST", body: { keep_id, merge_ids } }),
    analyze: (id: number) =>
      request<{ analysis: AnalysisOut; score: LeadScoreOut }>(`/opportunities/${id}/analyze`, {
        method: "POST",
      }),
    generateProposal: (id: number) =>
      request<ProposalOut>(`/opportunities/${id}/generate-proposal`, { method: "POST" }),
    proposalDecision: (
      proposalId: number,
      decision: "approve" | "reject",
      edited_content?: string | null,
      reason = ""
    ) =>
      request<ProposalOut>(`/opportunities/proposals/${proposalId}/decision`, {
        method: "POST",
        body: { decision, reason, ...(edited_content != null ? { edited_content } : {}) },
      }),
    submitProposal: (proposalId: number) =>
      request<{
        id: number;
        status: string;
        external_ref: string;
        result_url: string;
        error_detail: string;
      }>(`/opportunities/proposals/${proposalId}/submit`, { method: "POST" }),
  },

  sources: {
    list: () => request<SourceOut[]>("/sources"),
    update: (
      id: number,
      body: {
        is_enabled?: boolean;
        config?: Record<string, unknown>;
        schedule_minutes?: number | null;
        max_items_per_cycle?: number;
        rate_limit_per_minute?: number;
        capabilities?: Record<string, unknown>;
        compliance_notes?: string;
      }
    ) => request<SourceOut>(`/sources/${id}`, { method: "PATCH", body }),
    test: (id: number) =>
      request<{ ok: boolean; result?: Record<string, unknown>; error?: string }>(
        `/sources/${id}/test`,
        { method: "POST" }
      ),
    runAcceptance: (id: number) =>
      request<AcceptanceRunReport>(`/sources/${id}/acceptance`, { method: "POST" }),
    acceptance: (id: number) => request<AcceptanceRecord[]>(`/sources/${id}/acceptance`),
    sync: (id: number) => request<SyncSummary>(`/sources/${id}/sync`, { method: "POST" }),
    createAccount: (
      id: number,
      body: { label?: string; auth_method?: string; credentials: Record<string, string>; expires_at?: string | null }
    ) => request<AccountOut>(`/sources/${id}/accounts`, { method: "POST", body }),
    verifyAccount: (accountId: number) =>
      request<{ ok: boolean; result?: Record<string, unknown>; error?: string }>(
        `/sources/accounts/${accountId}/verify`,
        { method: "POST" }
      ),
    revokeAccount: (accountId: number) =>
      request<{ ok: boolean }>(`/sources/accounts/${accountId}/revoke`, { method: "POST" }),
    manualLead: (body: { url: string; title: string; description: string; customer_name?: string; source_key?: string }) =>
      request<{ outcome: string; opportunity_id: number | null }>("/sources/manual-lead", {
        method: "POST",
        body,
      }),
  },

  conversations: {
    list: (params: { takeover?: boolean; assigned_to_me?: boolean; page?: number; page_size?: number }) =>
      request<ConversationList>("/conversations", { query: params as Record<string, string | number | boolean> }),
    get: (id: number | string) => request<ConversationDetail>(`/conversations/${id}`),
    takeover: (id: number) =>
      request<{ ok: boolean; human_takeover: boolean }>(`/conversations/${id}/takeover`, { method: "POST" }),
    release: (id: number) =>
      request<{ ok: boolean; human_takeover: boolean }>(`/conversations/${id}/release`, { method: "POST" }),
    sendMessage: (id: number, content: string, message_id?: number | null) =>
      request<{ id: number; status: string }>(`/conversations/${id}/messages`, {
        method: "POST",
        body: { content, message_id: message_id ?? null },
      }),
    sendDraft: (convId: number, messageId: number) =>
      request<{ sent_as: string; id?: number; ok?: boolean }>(
        `/conversations/${convId}/messages/${messageId}/send-draft`,
        { method: "POST" }
      ),
    assign: (id: number, user_id: number) =>
      request<{ ok: boolean }>(`/conversations/${id}/assign`, { method: "POST", body: { user_id } }),
  },

  escalations: {
    list: (status = "open", limit = 50) =>
      request<EscalationOut[]>("/escalations", { query: { status, limit } }),
    act: (id: number, status: "acknowledged" | "resolved", note = "") =>
      request<{ ok: boolean; status: string }>(`/escalations/${id}`, {
        method: "POST",
        body: { status, note },
      }),
  },

  campaigns: {
    list: () => request<SearchProfileOut[]>("/campaigns"),
    create: (body: ProfileIn) => request<SearchProfileOut>("/campaigns", { method: "POST", body }),
    update: (id: number, body: ProfileIn) =>
      request<SearchProfileOut>(`/campaigns/${id}`, { method: "PUT", body }),
    remove: (id: number) => request<{ ok: boolean }>(`/campaigns/${id}`, { method: "DELETE" }),
  },

  pipeline: {
    stages: () => request<StageOut[]>("/pipeline/stages"),
    createStage: (name_fa: string, order = 99) =>
      request<{ id: number; key: string; name_fa: string }>("/pipeline/stages", {
        method: "POST",
        body: { name_fa, order },
      }),
    deleteStage: (id: number) =>
      request<{ ok: boolean }>(`/pipeline/stages/${id}`, { method: "DELETE" }),
    board: () => request<BoardColumn[]>("/pipeline/board"),
    assignments: () => request<AssignmentItem[]>("/pipeline/assignments"),
    setOwner: (oppId: number, owner_id: number | null) =>
      request<{ ok: boolean }>(`/pipeline/opportunities/${oppId}/owner`, {
        method: "POST",
        body: { owner_id },
      }),
  },

  notifications: {
    list: (params: { unread_only?: boolean; limit?: number; offset?: number }) =>
      request<NotificationList>("/notifications", { query: params as Record<string, boolean | number> }),
    unreadCount: () => request<{ unread: number }>("/notifications/unread-count"),
    markRead: (id: number) => request<{ ok: boolean }>(`/notifications/${id}/read`, { method: "POST" }),
    markAllRead: () => request<{ ok: boolean; updated: number }>("/notifications/read-all", { method: "POST" }),
    getPrefs: () => request<NotificationPrefs>("/notifications/preferences"),
    setPrefs: (body: Partial<NotificationPrefs>) =>
      request<{ ok: boolean; preferences: Record<string, string> }>("/notifications/preferences", {
        method: "PUT",
        body,
      }),
  },

  marketing: {
    // channels
    listChannels: () => request<MarketingChannelOut[]>("/marketing/channels"),
    createChannel: (body: Record<string, unknown>) =>
      request<MarketingChannelOut>("/marketing/channels", { method: "POST", body }),
    updateChannel: (id: number, body: Record<string, unknown>) =>
      request<MarketingChannelOut>(`/marketing/channels/${id}`, { method: "PATCH", body }),
    setChannelCredentials: (id: number, credentials: Record<string, string>) =>
      request<MarketingChannelOut>(`/marketing/channels/${id}/credentials`, {
        method: "POST",
        body: { credentials },
      }),
    verifyChannel: (id: number) =>
      request<{ ok: boolean; channel: string; verified: boolean; detail: string }>(
        `/marketing/channels/${id}/verify`,
        { method: "POST" }
      ),
    deleteChannel: (id: number) => request<{ ok: boolean }>(`/marketing/channels/${id}`, { method: "DELETE" }),

    // campaigns
    listCampaigns: () => request<MarketingCampaignOut[]>("/marketing/campaigns"),
    createCampaign: (body: MarketingCampaignIn) =>
      request<MarketingCampaignOut>("/marketing/campaigns", { method: "POST", body }),
    updateCampaign: (id: number, body: MarketingCampaignIn) =>
      request<MarketingCampaignOut>(`/marketing/campaigns/${id}`, { method: "PATCH", body }),
    generate: (id: number, body: { channel_keys?: string[]; count?: number }) =>
      request<ContentPieceOut[]>(`/marketing/campaigns/${id}/generate`, { method: "POST", body }),

    // content studio
    listContent: (params: { campaign_id?: number; status?: string; channel?: string; page?: number; page_size?: number }) =>
      request<ContentPieceOut[]>("/marketing/content", { query: params as Record<string, string | number> }),
    createContent: (body: {
      title: string; body: string; channel_key?: string; kind?: string; campaign_id?: number | null; hashtags?: string[]; cta?: string;
    }) => request<ContentPieceOut>("/marketing/content", { method: "POST", body }),
    approveContent: (id: number, body: { reason?: string; edited_content?: string | null } = {}) =>
      request<ContentPieceOut>(`/marketing/content/${id}/approve`, { method: "POST", body }),
    rejectContent: (id: number, reason = "") =>
      request<ContentPieceOut>(`/marketing/content/${id}/reject`, { method: "POST", body: { reason } }),
    scheduleContent: (id: number, scheduled_at: string, channel_key?: string | null) =>
      request<ContentPieceOut>(`/marketing/content/${id}/schedule`, {
        method: "POST",
        body: { scheduled_at, channel_key: channel_key ?? null },
      }),
    publishContent: (id: number) =>
      request<DistributionOut>(`/marketing/content/${id}/publish`, { method: "POST" }),
    publishPack: (id: number, target = "") =>
      request<PublishPack>(`/marketing/content/${id}/publish-pack`, { query: { target } }),

    // nurture
    listNurtures: () => request<NurtureSequenceOut[]>("/marketing/nurtures"),
    createNurture: (body: Record<string, unknown>) =>
      request<NurtureSequenceOut>("/marketing/nurtures", { method: "POST", body }),
    enroll: (body: { sequence_id: number; customer_id?: number | null; opportunity_id?: number | null }) =>
      request<{ id: number; status: string; current_step: number; next_due_at: string | null }>(
        "/marketing/nurtures/enroll",
        { method: "POST", body }
      ),

    // metrics + analytics
    recordMetric: (body: Record<string, unknown>) => request<{ id: number }>("/marketing/metrics", { method: "POST", body }),
    analytics: () => request<MarketingAnalytics>("/marketing/analytics"),
    analyticsCampaigns: () => request<CampaignLeaderRow[]>("/marketing/analytics/campaigns"),

    // editorial calendar
    calendar: (params: { start?: string; end?: string; campaign_id?: number } = {}) =>
      request<CalendarView>("/marketing/calendar", { query: params as Record<string, string | number> }),
    planCalendar: (body: { campaign_id: number; start?: string; days?: number; channels?: string[] }) =>
      request<{ planned: number; slot_ids: number[] }>("/marketing/calendar/plan", { method: "POST", body }),
    fillCalendarSlot: (id: number) =>
      request<ContentPieceOut>(`/marketing/calendar/${id}/fill`, { method: "POST" }),
    fillDueCalendar: (body: { through?: string; limit?: number; campaign_id?: number | null } = {}) =>
      request<{ filled: number; skipped_goal_met: number; piece_ids: number[] }>(
        "/marketing/calendar/fill-due", { method: "POST", body }),
    syncCalendar: () => request<Record<string, number>>("/marketing/calendar/sync", { method: "POST" }),
    cancelCalendarSlot: (id: number) => request<{ ok: boolean }>(`/marketing/calendar/${id}`, { method: "DELETE" }),

    // intelligence: angle learning, repurpose, reports, metrics import
    angles: (params: { campaign_id?: number } = {}) =>
      request<AnglePerf[]>("/marketing/analytics/angles", { query: params as Record<string, string | number> }),
    repurpose: (id: number, channels: string[]) =>
      request<ContentPieceOut[]>(`/marketing/content/${id}/repurpose`, { method: "POST", body: { channels } }),
    reportCampaign: (id: number) => request<CampaignReport>(`/marketing/reports/campaign/${id}`),
    reportsSummary: () => request<ReportsSummary>("/marketing/reports/summary"),
    importMetrics: (body: { csv: string; dry_run?: boolean; source?: string }) =>
      request<MetricImportResult>("/marketing/metrics/import", { method: "POST", body }),

    // best-time-to-post (from real publish history + imported metrics)
    timing: (params: { campaign_id?: number; min_pieces?: number } = {}) =>
      request<TimingInsights>("/marketing/analytics/timing", { query: params as Record<string, string | number> }),

    // content idea backlog
    ideas: (params: { status?: string; source?: string; campaign_id?: number; limit?: number } = {}) =>
      request<IdeaList>("/marketing/ideas", { query: params as Record<string, string | number> }),
    scanIdeas: (body: { campaign_id?: number; max_opportunities?: number; max_keywords?: number } = {}) =>
      request<IdeaScanResult>("/marketing/ideas/scan", { method: "POST", body }),
    createIdea: (body: {
      title: string; summary?: string; channel_key?: string; category?: string;
      campaign_id?: number | null; priority?: number;
    }) => request<ContentIdeaRow>("/marketing/ideas", { method: "POST", body }),
    setIdeaStatus: (id: number, status: string) =>
      request<ContentIdeaRow>(`/marketing/ideas/${id}/status`, { method: "POST", body: { status } }),
    produceIdea: (id: number, body: { campaign_id: number; channel_key: string }) =>
      request<ContentPieceOut>(`/marketing/ideas/${id}/produce`, { method: "POST", body }),

    // weekly digest
    digestPreview: (days = 7) => request<DigestPreview>("/marketing/digest/preview", { query: { days } }),
    sendDigest: (days = 7) =>
      request<DigestSendResult>("/marketing/digest/send", { query: { days }, method: "POST" }),
    schedulerStatus: () => request<SchedulerStatus>("/marketing/scheduler/status"),
    schedulerPreview: (params: { campaign_id?: number; channel_key?: string; horizon_days?: number; min_pieces?: number; limit?: number } = {}) =>
      request<SchedulerPreview>("/marketing/scheduler/preview", { query: params as Record<string, string | number> }),
    schedulerPlan: (body: { campaign_id?: number; channel_key?: string; from_dt?: string; horizon_days?: number; min_pieces?: number; limit?: number } = {}) =>
      request<SchedulerPlanResult>("/marketing/scheduler/plan", { method: "POST", body }),
    lineHealth: () => request<HealthSummary>("/marketing/health"),
    nudgeHealth: (body: { min_severity?: string; max_items?: number } = {}) =>
      request<HealthNudgeResult>("/marketing/health/nudge", { method: "POST", body }),
    performanceInsights: (campaignId?: number) =>
      request<PerformanceInsights>("/marketing/performance/insights", { query: campaignId ? { campaign_id: campaignId } : {} }),
    performanceContent: (params: { campaign_id?: number; channel_key?: string; status?: string; limit?: number } = {}) =>
      request<ScoreRow[]>("/marketing/performance/content", { query: params as Record<string, string | number> }),
    performanceChannels: (campaignId?: number) =>
      request<ChannelRoiRow[]>("/marketing/performance/channels", { query: campaignId ? { campaign_id: campaignId } : {} }),
    campaignLinks: (campaignId: number, target = "") =>
      request<CampaignLinks>("/marketing/links", { query: { campaign_id: campaignId, target } }),
    scoreIdeas: (campaignId?: number) =>
      request<IdeaScoreResult>("/marketing/ideas/score", { method: "POST", query: campaignId ? { campaign_id: campaignId } : {} }),
    autoQueueIdeas: (body: { n?: number; campaign_id?: number } = {}) =>
      request<IdeaAutoQueueResult>("/marketing/ideas/auto-queue", { method: "POST", body }),
    escalateReview: (body: { first_days?: number; admin_days?: number } = {}) =>
      request<EscalateResult>("/marketing/health/escalate", { method: "POST", body }),

    run: () => request<{ started: boolean; message: string }>("/marketing/run", { method: "POST" }),
  },

  operations: {
    dailyRun: () =>
      request<{ started: boolean; message: string }>("/operations/daily-run", { method: "POST" }),
    followupScan: () =>
      request<{ started: boolean; message: string }>("/operations/followup-scan", { method: "POST" }),
    status: () => request<OperationsStatus>("/operations/status"),
    jobs: (limit = 50, kind?: string) =>
      request<JobOut[]>("/operations/jobs", { query: { limit, kind } }),
  },

  admin: {
    companyProfile: () => request<CompanyProfileOut>("/admin/company-profile"),
    updateCompanyProfile: (body: Record<string, unknown>) =>
      request<{ ok: boolean; id: number }>("/admin/company-profile", { method: "PATCH", body }),
    services: () => request<ServiceOut[]>("/admin/services"),
    createService: (body: Record<string, unknown>) =>
      request<{ id: number }>("/admin/services", { method: "POST", body }),
    updateService: (id: number, body: Record<string, unknown>) =>
      request<{ ok: boolean }>(`/admin/services/${id}`, { method: "PATCH", body }),
    deleteService: (id: number) => request<{ ok: boolean }>(`/admin/services/${id}`, { method: "DELETE" }),
    portfolio: () => request<PortfolioOut[]>("/admin/portfolio"),
    createPortfolio: (body: Record<string, unknown>) =>
      request<{ id: number }>("/admin/portfolio", { method: "POST", body }),
    updatePortfolio: (id: number, body: Record<string, unknown>) =>
      request<{ ok: boolean }>(`/admin/portfolio/${id}`, { method: "PATCH", body }),
    deletePortfolio: (id: number) => request<{ ok: boolean }>(`/admin/portfolio/${id}`, { method: "DELETE" }),
    providers: () => request<ProviderOut[]>("/admin/ai/providers"),
    createProvider: (body: Record<string, unknown>) =>
      request<{ id: number }>("/admin/ai/providers", { method: "POST", body }),
    updateProvider: (id: number, body: Record<string, unknown>) =>
      request<{ ok: boolean }>(`/admin/ai/providers/${id}`, { method: "PATCH", body }),
    deleteProvider: (id: number) => request<{ ok: boolean }>(`/admin/ai/providers/${id}`, { method: "DELETE" }),
    healthCheck: () =>
      request<{ results: Array<Record<string, unknown>> }>("/admin/ai/providers/health-check", {
        method: "POST",
      }),
    usage: (days = 30) => request<UsageSummary>("/admin/ai/usage", { query: { days } }),
    codingAgents: () => request<CodingAgentOut[]>("/admin/coding-agents"),
    createCodingAgent: (body: Record<string, unknown>) =>
      request<CodingAgentOut>("/admin/coding-agents", { method: "POST", body }),
    updateCodingAgent: (id: number, body: Record<string, unknown>) =>
      request<CodingAgentOut>(`/admin/coding-agents/${id}`, { method: "PATCH", body }),
    deleteCodingAgent: (id: number) =>
      request<{ ok: boolean }>(`/admin/coding-agents/${id}`, { method: "DELETE" }),
    checkCodingAgent: (id: number) =>
      request<{ ok: boolean; detail: string; connector: CodingAgentOut }>(
        `/admin/coding-agents/${id}/check`, { method: "POST" }),
    models: () => request<ModelOut[]>("/admin/ai/models"),
    createModel: (body: Record<string, unknown>) =>
      request<{ id: number }>("/admin/ai/models", { method: "POST", body }),
    updateModel: (id: number, body: Record<string, unknown>) =>
      request<{ ok: boolean }>(`/admin/ai/models/${id}`, { method: "PATCH", body }),
    deleteModel: (id: number) => request<{ ok: boolean }>(`/admin/ai/models/${id}`, { method: "DELETE" }),
    policies: () => request<PolicyOut[]>("/admin/automation-policies"),
    createPolicy: (body: Record<string, unknown>) =>
      request<{ id: number }>("/admin/automation-policies", { method: "POST", body }),
    updatePolicy: (id: number, body: Record<string, unknown>) =>
      request<{ ok: boolean }>(`/admin/automation-policies/${id}`, { method: "PATCH", body }),
    deletePolicy: (id: number) =>
      request<{ ok: boolean }>(`/admin/automation-policies/${id}`, { method: "DELETE" }),
    settings: () => request<SettingsOut>("/admin/settings"),
    setEngine: (body: { ai_engine?: string; builder_engine?: string }) =>
      request<{ ok: boolean; engine: NonNullable<SettingsOut["engine"]> }>("/admin/settings/engine", {
        method: "PUT",
        body,
      }),
    setScoringWeights: (weights: Record<string, number>) =>
      request<{ ok: boolean; scoring_weights: Record<string, number> }>("/admin/settings/scoring-weights", {
        method: "PUT",
        body: { weights },
      }),
    setDailyRun: (hour: number, minute: number, enabled: boolean) =>
      request<{ ok: boolean; daily_run: SettingsOut["daily_run"] }>("/admin/settings/daily-run", {
        method: "PUT",
        body: { hour, minute, enabled },
      }),
    setTelegramBot: (body: { bot_token?: string | null; chat_id?: string | null; enabled: boolean }) =>
      request<{ ok: boolean; telegram_bot: SettingsOut["telegram_bot"] }>("/admin/settings/telegram-bot", {
        method: "PUT",
        body,
      }),
    setBranding: (body: Partial<BrandingOut>) =>
      request<{ ok: boolean; branding: BrandingOut }>("/admin/settings/branding", {
        method: "PUT",
        body,
      }),
    auditLogs: (limit = 200, action?: string) =>
      request<AuditLogOut[]>("/admin/audit-logs", { query: { limit, action } }),
    acceptance: () => request<{ sources: AcceptanceRecord[] }>("/admin/acceptance"),
  },
};
