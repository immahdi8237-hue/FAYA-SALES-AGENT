"""Complete relational data model for FAYA Sales Agent (spec §25 + addendum)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# --------------------------------------------------------------------------- users & rbac
class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(128), default="")
    # admin | sales_manager | employee | technical_reviewer | readonly
    role: Mapped[str] = mapped_column(String(32), default="employee")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # approved (seeded/admin-created) | pending (self-service signup awaiting review) | rejected
    signup_status: Mapped[str] = mapped_column(String(16), default="approved", index=True)
    review_note: Mapped[str] = mapped_column(String(255), default="")
    expertise: Mapped[list] = mapped_column(JSON, default=list)  # service categories for auto-assignment
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)  # channel -> min urgency


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {"*"},
    "sales_manager": {
        "opportunities:read", "opportunities:write", "conversations:read", "conversations:write",
        "proposals:approve", "submissions:trigger", "pipeline:write", "sources:read",
        "campaigns:write", "reports:read", "notifications:read", "daily_run:trigger", "assignments:write",
        "marketing:write", "content:approve", "channels:manage", "nurture:write",
        "projects:read", "projects:write", "agent:dispatch",
    },
    "employee": {
        "opportunities:read", "opportunities:write", "conversations:read", "conversations:write",
        "pipeline:write", "sources:read", "reports:read", "notifications:read", "daily_run:trigger",
        "marketing:write", "nurture:write",
        "projects:read", "projects:write",
    },
    "technical_reviewer": {"opportunities:read", "conversations:read", "proposals:review", "reports:read", "notifications:read", "content:approve", "projects:read"},
    "readonly": {"opportunities:read", "conversations:read", "sources:read", "reports:read", "notifications:read", "projects:read"},
}

# Content lifecycle (draft -> human approval gate -> schedule -> publish). Nothing is published
# to a live audience without an explicit human approval, mirroring the proposal submission gate.
CONTENT_STATUSES = ["draft", "awaiting_approval", "approved", "rejected", "scheduled", "published", "failed"]
CAMPAIGN_STATUSES = ["draft", "active", "paused", "completed", "archived"]
CAMPAIGN_OBJECTIVES = ["brand_awareness", "lead_gen", "product_launch", "content", "retarget", "nurture"]


# --------------------------------------------------------------------------- company profile
class CompanyProfile(TimestampMixin, Base):
    __tablename__ = "company_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(255), default="شرکت فناوران ایده یاسان آدلان")
    brand_name: Mapped[str] = mapped_column(String(128), default="FAYA TECH")
    brand_name_fa: Mapped[str] = mapped_column(String(128), default="فایاتک")
    description: Mapped[str] = mapped_column(Text, default="")
    communication_identity: Mapped[str] = mapped_column(Text, default="")  # how AI signs messages
    approved_statements: Mapped[list] = mapped_column(JSON, default=list)  # only verified marketing claims
    contact_info: Mapped[dict] = mapped_column(JSON, default=dict)
    pricing_policy: Mapped[dict] = mapped_column(JSON, default=dict)  # approved pricing/duration policy or empty
    team_info: Mapped[list] = mapped_column(JSON, default=list)

    services: Mapped[list[Service]] = relationship(back_populates="company_profile")
    portfolio: Mapped[list[PortfolioItem]] = relationship(back_populates="company_profile")


class Service(TimestampMixin, Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_profile_id: Mapped[int] = mapped_column(ForeignKey("company_profiles.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(64), index=True)  # software|design|ai|digital|infra|education
    name_fa: Mapped[str] = mapped_column(String(255))
    name_en: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    related_services: Mapped[list] = mapped_column(JSON, default=list)  # names of complementary services
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    company_profile: Mapped[CompanyProfile] = relationship(back_populates="services")


class PortfolioItem(TimestampMixin, Base):
    __tablename__ = "portfolio_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_profile_id: Mapped[int] = mapped_column(ForeignKey("company_profiles.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)  # only verified items may be cited by AI

    company_profile: Mapped[CompanyProfile] = relationship(back_populates="portfolio")


# --------------------------------------------------------------------------- sources & connectors
class Source(TimestampMixin, Base):
    """A monitored platform. Statuses are evidence-based and never interchangeable:
    implemented -> configured -> authenticated -> tested -> operational (or error/awaiting_credentials)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # connector registry key
    name: Mapped[str] = mapped_column(String(128))
    name_fa: Mapped[str] = mapped_column(String(128), default="")
    # official_api | authorized_browser | public_readonly | partial | manual_only | unavailable | test_only
    integration_kind: Mapped[str] = mapped_column(String(32), default="public_readonly")
    base_url: Mapped[str] = mapped_column(String(512), default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="implemented")
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # non-sensitive connector config
    capabilities: Mapped[dict] = mapped_column(JSON, default=dict)  # declared capability flags
    verified_capabilities: Mapped[dict] = mapped_column(JSON, default=dict)  # only set after successful tests
    schedule_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # polling interval
    max_items_per_cycle: Mapped[int] = mapped_column(Integer, default=25)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=10)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    compliance_notes: Mapped[str] = mapped_column(Text, default="")

    accounts: Mapped[list[ConnectedAccount]] = relationship(back_populates="source")
    acceptance_records: Mapped[list[ConnectorAcceptance]] = relationship(back_populates="source")


class ConnectedAccount(TimestampMixin, Base):
    __tablename__ = "connected_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(128), default="")
    account_ref: Mapped[str] = mapped_column(String(255), default="")  # public account identifier
    # api_key | oauth | access_token | browser_session | username_password
    auth_method: Mapped[str] = mapped_column(String(32), default="browser_session")
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="")  # Fernet ciphertext; never exposed
    encrypted_session_state: Mapped[str] = mapped_column(Text, default="")  # browser storage state ciphertext
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending|active|expired|revoked|error
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")

    source: Mapped[Source] = relationship(back_populates="accounts")


class ConnectorAcceptance(TimestampMixin, Base):
    """Evidence-based acceptance gate records per connector capability (addendum §6-7)."""

    __tablename__ = "connector_acceptances"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    capability: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="untested")  # untested|passed|failed|unsupported
    tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)  # record ids/urls, logs excerpt, counts
    notes: Mapped[str] = mapped_column(Text, default="")

    source: Mapped[Source] = relationship(back_populates="acceptance_records")


# --------------------------------------------------------------------------- search config
class SearchProfile(TimestampMixin, Base):
    __tablename__ = "search_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    service_category: Mapped[str] = mapped_column(String(64), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    semantic_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    exact_match_only: Mapped[bool] = mapped_column(Boolean, default=False)
    languages: Mapped[list] = mapped_column(JSON, default=lambda: ["fa"])
    industries: Mapped[list] = mapped_column(JSON, default=list)
    source_keys: Mapped[list] = mapped_column(JSON, default=list)  # empty = all enabled sources
    min_budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    project_types: Mapped[list] = mapped_column(JSON, default=list)

    keywords: Mapped[list[Keyword]] = relationship(back_populates="profile", cascade="all, delete-orphan")


class Keyword(TimestampMixin, Base):
    __tablename__ = "keywords"

    id: Mapped[int] = mapped_column(primary_key=True)
    search_profile_id: Mapped[int] = mapped_column(ForeignKey("search_profiles.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(255), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="include")  # include|exclude|synonym
    exact_match: Mapped[bool] = mapped_column(Boolean, default=False)

    profile: Mapped[SearchProfile] = relationship(back_populates="keywords")


# --------------------------------------------------------------------------- opportunities
class Customer(TimestampMixin, Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    platform_ref: Mapped[str] = mapped_column(String(255), default="", index=True)
    url: Mapped[str] = mapped_column(String(512), default="")
    credibility_notes: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")

    opportunities: Mapped[list[Opportunity]] = relationship(back_populates="customer")


class Opportunity(TimestampMixin, Base):
    __tablename__ = "opportunities"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), index=True)
    external_ref: Mapped[str] = mapped_column(String(255), default="", index=True)
    title: Mapped[str] = mapped_column(String(512))
    title_normalized: Mapped[str] = mapped_column(String(512), default="", index=True)
    description_raw: Mapped[str] = mapped_column(Text, default="")  # untouched original
    description_normalized: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(768), default="")
    url_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    dedup_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    duplicate_candidates: Mapped[list] = mapped_column(JSON, default=list)  # [{opportunity_id, similarity, reason}]

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    budget_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    budget_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(16), default="IRR")
    category: Mapped[str] = mapped_column(String(128), default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)
    technologies: Mapped[list] = mapped_column(JSON, default=list)
    external_status: Mapped[str] = mapped_column(String(64), default="")
    proposal_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_data: Mapped[dict] = mapped_column(JSON, default=dict)  # original source payload, kept separate from AI output

    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    matched_search_profile_id: Mapped[int | None] = mapped_column(ForeignKey("search_profiles.id", ondelete="SET NULL"), nullable=True)
    match_reason: Mapped[str] = mapped_column(String(255), default="")  # keyword | semantic | manual

    # pipeline
    stage: Mapped[str] = mapped_column(String(64), default="newly_discovered", index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="", index=True)  # excellent|high|moderate|low|unsuitable
    score: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lost_reason: Mapped[str] = mapped_column(String(255), default="")

    customer: Mapped[Customer | None] = relationship(back_populates="opportunities")
    analyses: Mapped[list[OpportunityAnalysis]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    lead_scores: Mapped[list[LeadScore]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    proposals: Mapped[list[Proposal]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    submissions: Mapped[list[Submission]] = relationship(back_populates="opportunity")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="opportunity")
    extra_sources: Mapped[list[OpportunitySource]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    tasks: Mapped[list[OpportunityTask]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")
    follow_ups: Mapped[list[FollowUp]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")


class OpportunitySource(TimestampMixin, Base):
    """Additional source links for grouped duplicates — all original links are preserved."""

    __tablename__ = "opportunity_sources"
    __table_args__ = (UniqueConstraint("opportunity_id", "source_id", "url_hash", name="uq_opp_source_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"))
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    external_ref: Mapped[str] = mapped_column(String(255), default="")
    url: Mapped[str] = mapped_column(String(768), default="")
    url_hash: Mapped[str] = mapped_column(String(64), default="")
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    opportunity: Mapped[Opportunity] = relationship(back_populates="extra_sources")


class OpportunityAnalysis(TimestampMixin, Base):
    """AI-generated structured Persian analysis (spec §10). Kept separate from raw source data."""

    __tablename__ = "opportunity_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(128), default="")
    summary_fa: Mapped[str] = mapped_column(Text, default="")              # خلاصه پروژه
    real_need_fa: Mapped[str] = mapped_column(Text, default="")             # نیاز واقعی کارفرما
    business_problem_fa: Mapped[str] = mapped_column(Text, default="")      # مسئله اصلی مشتری
    proposed_solution_fa: Mapped[str] = mapped_column(Text, default="")     # راهکار پیشنهادی
    matched_services: Mapped[list] = mapped_column(JSON, default=list)      # خدمات مرتبط فایاتک
    technologies: Mapped[list] = mapped_column(JSON, default=list)          # فناوری‌ها و تخصص‌های موردنیاز
    capability_match: Mapped[str] = mapped_column(String(32), default="")   # میزان تطابق: high|medium|low|none
    ambiguities: Mapped[list] = mapped_column(JSON, default=list)           # ابهامات و اطلاعات ناقص
    risks: Mapped[list] = mapped_column(JSON, default=list)                 # ریسک‌های احتمالی
    upsell_opportunities: Mapped[list] = mapped_column(JSON, default=list)  # فرصت‌های فروش خدمات مکمل
    entry_strategy_fa: Mapped[str] = mapped_column(Text, default="")        # پیشنهاد استراتژی ورود
    worth_pursuing: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)  # explicit AI assumptions, separated from facts
    raw_response: Mapped[dict] = mapped_column(JSON, default=dict)

    opportunity: Mapped[Opportunity] = relationship(back_populates="analyses")


class LeadScore(TimestampMixin, Base):
    __tablename__ = "lead_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    classification: Mapped[str] = mapped_column(String(32), default="")  # excellent|high|moderate|low|unsuitable
    dimensions: Mapped[list] = mapped_column(JSON, default=list)
    # [{key, label_fa, weight, score(0-10), earned, explanation_fa}]
    explanation_fa: Mapped[str] = mapped_column(Text, default="")
    scored_by: Mapped[str] = mapped_column(String(32), default="ai")  # ai|heuristic

    opportunity: Mapped[Opportunity] = relationship(back_populates="lead_scores")


class Proposal(TimestampMixin, Base):
    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    # concise|technical|business|consultation
    style: Mapped[str] = mapped_column(String(32), default="concise")
    content: Mapped[str] = mapped_column(Text, default="")
    char_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    # draft|awaiting_approval|approved|rejected|submitted|failed
    budget_field: Mapped[str] = mapped_column(String(128), default="")   # left empty for human review unless policy configured
    duration_field: Mapped[str] = mapped_column(String(128), default="")
    validation: Mapped[dict] = mapped_column(JSON, default=dict)  # compliance agent results
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    model: Mapped[str] = mapped_column(String(128), default="")

    opportunity: Mapped[Opportunity] = relationship(back_populates="proposals")
    submissions: Mapped[list[Submission]] = relationship(back_populates="proposal")


class Submission(TimestampMixin, Base):
    """Every external submission attempt is logged; status confirmed only on platform confirmation."""

    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_submission_idempotency"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"))
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("connected_accounts.id", ondelete="SET NULL"), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)  # pending|confirmed|failed|skipped
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_ref: Mapped[str] = mapped_column(String(255), default="")
    result_url: Mapped[str] = mapped_column(String(768), default="")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String(32), default="manual")  # manual|conditional_auto|autonomous|test

    proposal: Mapped[Proposal] = relationship(back_populates="submissions")
    opportunity: Mapped[Opportunity] = relationship(back_populates="submissions")


# --------------------------------------------------------------------------- project delivery spine
# A won opportunity becomes a Project: the backbone that carries the agreed scope from sale to
# delivery. delivery_mode is the hook where an external coding agent (MCP) will plug in later;
# today it stays "manual" so nothing is dispatched to a real client without a human gate.
PROJECT_STATUSES = ["intake", "briefing", "in_delivery", "in_review", "delivered", "on_hold", "archived"]


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), default="", index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True)
    proposal_id: Mapped[int | None] = mapped_column(ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)

    title: Mapped[str] = mapped_column(String(512), default="")
    summary: Mapped[str] = mapped_column(Text, default="")            # agreed scope / brief
    deliverables: Mapped[list] = mapped_column(JSON, default=list)    # [{title, note}]
    milestones: Mapped[list] = mapped_column(JSON, default=list)      # [{title, due, status}]

    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(16), default="IRR")
    status: Mapped[str] = mapped_column(String(32), default="intake", index=True)
    delivery_mode: Mapped[str] = mapped_column(String(32), default="manual")  # manual|agent_dispatch (reserved)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    # client hand-off (human gated): recorded when a manager sends the finished work to the customer
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_note: Mapped[str] = mapped_column(Text, default="")
    delivery_task_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    opportunity: Mapped[Opportunity | None] = relationship()
    proposal: Mapped[Proposal | None] = relationship()
    customer: Mapped[Customer | None] = relationship()
    owner: Mapped[User | None] = relationship()


# --------------------------------------------------------------------------- coding-agent dispatch
# A project's agreed scope is compiled into a structured build brief and packaged as an AgentTask.
# The task is created as a draft, then a human approves it (the gate), then it is handed to a coding
# agent adapter. No adapter is wired yet, so dispatch is refused until one is configured — nothing is
# ever sent to an agent or a client without both a human approval and a real adapter.
AGENT_TASK_STATUSES = ["draft", "ready", "dispatched", "in_progress", "review", "completed", "failed", "cancelled"]


class AgentTask(TimestampMixin, Base):
    __tablename__ = "agent_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), default="", index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)

    title: Mapped[str] = mapped_column(String(512), default="")
    brief: Mapped[str] = mapped_column(Text, default="")            # human-readable build brief
    payload: Mapped[dict] = mapped_column(JSON, default=dict)       # machine context handed to the adapter

    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    agent_kind: Mapped[str] = mapped_column(String(64), default="mcp_coding_agent")  # reserved adapter id

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    result_summary: Mapped[str] = mapped_column(Text, default="")
    result_ref: Mapped[str] = mapped_column(String(512), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    # return path: what the builder produced, and the running progress log (human or agent)
    outputs: Mapped[list] = mapped_column(JSON, default=list)     # [{title, url, note}]
    progress_log: Mapped[list] = mapped_column(JSON, default=list)  # [{at, by, note}]

    project: Mapped[Project | None] = relationship()
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id])
    approved_by: Mapped[User | None] = relationship(foreign_keys=[approved_by_id])


class CodingAgent(TimestampMixin, Base):
    """An external coding agent this platform can hand an approved build brief to.

    `agent_key` is the adapter id an AgentTask names, so dispatch resolves the connector from the
    database instead of from hard-coded code. The auth token is Fernet-encrypted and never leaves
    the API; health/dispatch state only records what the remote endpoint actually answered."""

    __tablename__ = "coding_agents"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(128), default="")
    base_url: Mapped[str] = mapped_column(String(512), default="")  # scheme + host (+ optional port)
    dispatch_path: Mapped[str] = mapped_column(String(256), default="/v1/tasks")
    health_path: Mapped[str] = mapped_column(String(256), default="/health")
    encrypted_token: Mapped[str] = mapped_column(Text, default="")  # Fernet ciphertext; never exposed
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=20)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    health_status: Mapped[str] = mapped_column(String(16), default="unknown")  # unknown|healthy|down
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_dispatch_ref: Mapped[str] = mapped_column(String(512), default="")


# --------------------------------------------------------------------------- billing & revenue
# Money is only ever recorded by a human (later: a payment gateway webhook). The agent can draft an
# invoice from the agreed project price but cannot mark it paid, so reported revenue never comes from
# an assumption. Payment status is derived from the payments actually recorded against an invoice.
INVOICE_STATUSES = ["draft", "sent", "partially_paid", "paid", "cancelled"]


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), default="", index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)

    title: Mapped[str] = mapped_column(String(512), default="")
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(16), default="IRR")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)

    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    project: Mapped[Project] = relationship()
    customer: Mapped[Customer | None] = relationship()
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id])
    payments: Mapped[list["Payment"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    method: Mapped[str] = mapped_column(String(32), default="manual")  # manual|cash|card|transfer|gateway
    reference: Mapped[str] = mapped_column(String(128), default="")
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    note: Mapped[str] = mapped_column(Text, default="")

    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    invoice: Mapped[Invoice] = relationship(back_populates="payments")


# --------------------------------------------------------------------------- conversations
class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("connected_accounts.id", ondelete="SET NULL"), nullable=True)
    external_ref: Mapped[str] = mapped_column(String(255), default="", index=True)
    negotiation_stage: Mapped[str] = mapped_column(String(32), default="initial")
    # initial|responded|negotiating|meeting|awaiting_human|closed
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    takeover_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    takeover_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pending_questions: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)  # active|closed

    opportunity: Mapped[Opportunity | None] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(back_populates="conversation", cascade="all, delete-orphan")
    escalations: Mapped[list[Escalation]] = relationship(back_populates="conversation", cascade="all, delete-orphan")
    follow_ups: Mapped[list[FollowUp]] = relationship(back_populates="conversation", cascade="all, delete-orphan")


class Message(TimestampMixin, Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    # inbound | outbound_ai | outbound_human | draft_ai
    direction: Mapped[str] = mapped_column(String(16), index=True)
    author_label: Mapped[str] = mapped_column(String(128), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    intent: Mapped[str] = mapped_column(String(48), default="")
    # interested|details|technical|price|delivery|meeting|portfolio|scope_negotiation|terms_negotiation
    # |clarification|rejected|revision|general|suspicious|""
    intent_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    suggested_action: Mapped[str] = mapped_column(String(64), default="")  # auto_reply|escalate|human_only|none
    external_ref: Mapped[str] = mapped_column(String(255), default="")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="new")  # new|processed|sent|failed
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Escalation(TimestampMixin, Base):
    __tablename__ = "escalations"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=True, index=True)
    reason: Mapped[str] = mapped_column(String(255), default="")
    reason_fa: Mapped[str] = mapped_column(Text, default="")
    urgency: Mapped[str] = mapped_column(String(16), default="normal", index=True)  # low|normal|high|critical
    payload: Mapped[dict] = mapped_column(JSON, default=dict)  # snapshot: customer, score, analysis refs, latest message
    suggested_response: Mapped[str] = mapped_column(Text, default="")
    recommended_action_fa: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open|acknowledged|resolved
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str] = mapped_column(Text, default="")

    conversation: Mapped[Conversation | None] = relationship(back_populates="escalations")


class Assignment(TimestampMixin, Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(32))  # opportunity|conversation
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rule: Mapped[str] = mapped_column(String(64), default="manual")  # manual|category_rule|workload|availability
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(String(255), default="")


# --------------------------------------------------------------------------- notifications / follow-ups / tasks
class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(16), default="inapp")  # inapp|email|telegram
    type: Mapped[str] = mapped_column(String(48), index=True)
    # high_value_opportunity|proposal_submitted|customer_reply|serious_interest|meeting_requested
    # |negotiation_approval|connector_down|reauth_required|urgent_task|job_failed
    title: Mapped[str] = mapped_column(String(255), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(512), default="")  # deep link into the app
    urgency: Mapped[str] = mapped_column(String(16), default="normal")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending|sent|failed|read
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    external_chat_id: Mapped[str] = mapped_column(String(128), default="")  # for telegram channel


class FollowUp(TimestampMixin, Base):
    __tablename__ = "follow_ups"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=True, index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    policy_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending|sent|cancelled|escalated
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[str] = mapped_column(Text, default="")

    opportunity: Mapped[Opportunity | None] = relationship(back_populates="follow_ups")
    conversation: Mapped[Conversation | None] = relationship(back_populates="follow_ups")


class OpportunityTask(TimestampMixin, Base):
    __tablename__ = "opportunity_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|done|cancelled
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    opportunity: Mapped[Opportunity] = relationship(back_populates="tasks")


class ActivityLog(TimestampMixin, Base):
    """Complete activity history for opportunities/conversations (pipeline audit trail)."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")


class PipelineStage(TimestampMixin, Base):
    __tablename__ = "pipeline_stages"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name_fa: Mapped[str] = mapped_column(String(128))
    order: Mapped[int] = mapped_column(Integer, default=0)
    is_won: Mapped[bool] = mapped_column(Boolean, default=False)
    is_lost: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)  # system stages cannot be deleted


# --------------------------------------------------------------------------- automation & AI config
class AutomationPolicy(TimestampMixin, Base):
    __tablename__ = "automation_policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(16), default="global")  # global|source|service_category
    scope_ref: Mapped[str] = mapped_column(String(64), default="")
    # A_manual | B_conditional_auto | C_autonomous
    approval_mode: Mapped[str] = mapped_column(String(24), default="A_manual")
    auto_submit_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    min_score_auto_submit: Mapped[int] = mapped_column(Integer, default=85)
    max_auto_submits_per_day: Mapped[int] = mapped_column(Integer, default=5)
    auto_reply_intents: Mapped[list] = mapped_column(JSON, default=list)  # intents AI may answer without human
    conversation_auto_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    followup_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    followup_intervals_hours: Mapped[list] = mapped_column(JSON, default=lambda: [48, 96])
    max_followups: Mapped[int] = mapped_column(Integer, default=2)
    daily_action_limits: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AIProvider(TimestampMixin, Base):
    __tablename__ = "ai_providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    # openai_compatible | anthropic | gemini
    kind: Mapped[str] = mapped_column(String(32), default="openai_compatible")
    base_url: Mapped[str] = mapped_column(String(512), default="")
    encrypted_api_key: Mapped[str] = mapped_column(Text, default="")  # Fernet ciphertext
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    health_status: Mapped[str] = mapped_column(String(16), default="unknown")  # unknown|healthy|degraded|down
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class AIModel(TimestampMixin, Base):
    __tablename__ = "ai_models"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("ai_providers.id", ondelete="CASCADE"))
    model_name: Mapped[str] = mapped_column(String(128))
    # analyze|score|propose|classify|converse|followup|quality
    task: Mapped[str] = mapped_column(String(32), index=True)
    priority: Mapped[int] = mapped_column(Integer, default=1)  # lower = preferred
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048)
    temperature: Mapped[float] = mapped_column(Float, default=0.3)
    cost_per_1k_input: Mapped[float] = mapped_column(Float, default=0.0)
    cost_per_1k_output: Mapped[float] = mapped_column(Float, default=0.0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    provider: Mapped[AIProvider] = relationship()


class UsageRecord(Base):
    __tablename__ = "usage_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    provider_name: Mapped[str] = mapped_column(String(64), default="")
    model_name: Mapped[str] = mapped_column(String(128), default="")
    task: Mapped[str] = mapped_column(String(32), default="", index=True)
    agent: Mapped[str] = mapped_column(String(48), default="")
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), default="")
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)  # never contains plaintext secrets
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class BackgroundJob(TimestampMixin, Base):
    __tablename__ = "background_jobs"
    __table_args__ = (Index("ix_bg_jobs_status", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(64), index=True)  # daily_run|source_sync|conversation_check|followup_scan|health_check
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|running|success|failed
    lock_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)  # prevents duplicate concurrent runs
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class ExecutionReport(TimestampMixin, Base):
    """Daily operation report — every item links to underlying records; never simulated."""

    __tablename__ = "execution_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_kind: Mapped[str] = mapped_column(String(16), default="manual")  # manual|scheduled
    background_job_id: Mapped[int | None] = mapped_column(ForeignKey("background_jobs.id", ondelete="SET NULL"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|success|partial|failed
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    per_source: Mapped[list] = mapped_column(JSON, default=list)
    search_profiles_used: Mapped[list] = mapped_column(JSON, default=list)
    opportunities: Mapped[list] = mapped_column(JSON, default=list)   # [{id, title, score, status, links}]
    proposals: Mapped[list] = mapped_column(JSON, default=list)        # [{id, opportunity_id, status}]
    submissions: Mapped[list] = mapped_column(JSON, default=list)      # [{id, status, external_ref, error}]
    new_responses: Mapped[list] = mapped_column(JSON, default=list)    # [{message_id, conversation_id, intent}]
    escalations: Mapped[list] = mapped_column(JSON, default=list)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    recommendations_fa: Mapped[list] = mapped_column(JSON, default=list)


class AppSetting(TimestampMixin, Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)


# --------------------------------------------------------------------------- marketing
class MarketingChannel(TimestampMixin, Base):
    """An *owned* publishing destination (Telegram channel, email list, blog, LinkedIn page).
    Distinct from discovery Sources. Publishing is human-approval-gated and evidence-based:
    a channel may only auto-publish after its 'publish' capability is verified by a real or
    synthetic (test) send. Credentials are Fernet-encrypted and never returned by the API."""

    __tablename__ = "marketing_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # telegram_channel|email_list|website_blog|linkedin_page|instagram|test
    name: Mapped[str] = mapped_column(String(128))
    name_fa: Mapped[str] = mapped_column(String(128), default="")
    # official_api | smtp | cms | manual | test_only
    integration_kind: Mapped[str] = mapped_column(String(32), default="manual")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="implemented")  # implemented|configured|operational|awaiting_credentials|error
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # non-sensitive (channel @name, audience label, base url)
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="")  # bot token / smtp overrides; never exposed
    verified_capabilities: Mapped[dict] = mapped_column(JSON, default=dict)  # {"publish": {tested_at, evidence}}
    max_items_per_day: Mapped[int] = mapped_column(Integer, default=5)
    last_publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class Campaign(TimestampMixin, Base):
    """A real marketing campaign (Attract/Engage leg of the line) — NOT the discovery SearchProfile.
    Groups content pieces and nurturing under an objective, channels, cadence and KPI targets."""

    __tablename__ = "marketing_campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    objective: Mapped[str] = mapped_column(String(32), default="lead_gen", index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    theme: Mapped[str] = mapped_column(String(512), default="")            # موضوع/پیشنهاد محوری
    services: Mapped[list] = mapped_column(JSON, default=list)            # canonical FAYA service names promoted
    channels: Mapped[list] = mapped_column(JSON, default=list)            # marketing channel keys
    audience: Mapped[dict] = mapped_column(JSON, default=dict)            # {industries, personas, segments}
    cadence_days: Mapped[int] = mapped_column(Integer, default=7)         # content production interval
    goal_pieces: Mapped[int] = mapped_column(Integer, default=8)          # pieces to produce
    goal_leads: Mapped[int] = mapped_column(Integer, default=0)           # marketing-qualified leads target
    budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(16), default="IRR")
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False)    # only honoured for verified channels
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_from: Mapped[str] = mapped_column(String(16), default="manual")  # manual|autopilot
    tags: Mapped[list] = mapped_column(JSON, default=list)

    content_pieces: Mapped[list[ContentPiece]] = relationship(back_populates="campaign", cascade="all, delete-orphan")


class ContentPiece(TimestampMixin, Base):
    """A marketing content asset produced for our own audience (blog/social/ad/email). Kept apart
    from sales Proposals. Local-engine output is labelled model='local-rules' and must clear the
    quality gate + human approval before it can be scheduled or published."""

    __tablename__ = "marketing_content"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    channel_key: Mapped[str] = mapped_column(String(64), default="", index=True)
    kind: Mapped[str] = mapped_column(String(32), default="social_post", index=True)  # social_post|blog_article|ad_copy|email_newsletter|video_script
    title: Mapped[str] = mapped_column(String(512), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    cta: Mapped[str] = mapped_column(String(512), default="")
    angle: Mapped[str] = mapped_column(String(32), default="")            # problem_solution|how_to|myth_bust|case|offer
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    engine: Mapped[str] = mapped_column(String(32), default="local-rules")
    model: Mapped[str] = mapped_column(String(128), default="")
    validation: Mapped[dict] = mapped_column(JSON, default=dict)           # quality gate result
    source_insight: Mapped[dict] = mapped_column(JSON, default=dict)       # provenance: services/cluster/opportunity ids
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str] = mapped_column(Text, default="")

    campaign: Mapped[Campaign | None] = relationship(back_populates="content_pieces")
    distributions: Mapped[list[Distribution]] = relationship(back_populates="content", cascade="all, delete-orphan")


class Distribution(TimestampMixin, Base):
    """Every publish attempt is logged; status confirmed only on a real channel acknowledgement
    (Telegram API id / test channel), never assumed."""

    __tablename__ = "marketing_distributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    content_piece_id: Mapped[int] = mapped_column(ForeignKey("marketing_content.id", ondelete="CASCADE"), index=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("marketing_channels.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)  # pending|confirmed|failed|skipped
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_url: Mapped[str] = mapped_column(String(768), default="")
    external_ref: Mapped[str] = mapped_column(String(255), default="")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String(32), default="manual")  # manual|autonomous|test

    content: Mapped[ContentPiece] = relationship(back_populates="distributions")


class NurtureSequence(TimestampMixin, Base):
    """A timed drip applied to an audience contact (customer/opportunity). Messages are drafted by
    the local engine; actual sending honours the same approval/verification gates as follow-ups."""

    __tablename__ = "nurture_sequences"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    goal: Mapped[str] = mapped_column(String(32), default="engagement")   # engagement|reactivation|education|offer
    channel_key: Mapped[str] = mapped_column(String(64), default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)               # [{order, delay_days, kind, message}]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    stop_on_reply: Mapped[bool] = mapped_column(Boolean, default=True)


class NurtureEnrollment(TimestampMixin, Base):
    __tablename__ = "nurture_enrollments"

    id: Mapped[int] = mapped_column(primary_key=True)
    sequence_id: Mapped[int] = mapped_column(ForeignKey("nurture_sequences.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=True, index=True)
    current_step: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)  # active|completed|stopped|escalated
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    last_message: Mapped[str] = mapped_column(Text, default="")


class MarketingMetric(TimestampMixin, Base):
    """Honest engagement data. `source` records provenance: manual entry, CSV/import, or `derived`
    from real app events (an opportunity collected from a campaign). Never fabricated by the agent."""

    __tablename__ = "marketing_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    content_piece_id: Mapped[int | None] = mapped_column(ForeignKey("marketing_content.id", ondelete="CASCADE"), nullable=True, index=True)
    channel_key: Mapped[str] = mapped_column(String(64), default="", index=True)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    engagements: Mapped[int] = mapped_column(Integer, default=0)
    leads: Mapped[int] = mapped_column(Integer, default=0)
    mqls: Mapped[int] = mapped_column(Integer, default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual|import|derived


class CalendarSlot(TimestampMixin, Base):
    """A planned publishing slot in the marketing editorial calendar: one (campaign, channel, date).
    Filling a slot produces a gate-compliant ContentPiece; it NEVER auto-approves or auto-publishes.
    Scheduling and publishing still obey the human-approval gate and the channel-verification gate —
    the calendar only plans ahead and stages drafts for a human reviewer."""

    __tablename__ = "marketing_calendar_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True)
    channel_key: Mapped[str] = mapped_column(String(64), default="", index=True)
    slot_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    angle: Mapped[str] = mapped_column(String(32), default="")            # problem_solution|how_to|myth_bust|case|offer
    status: Mapped[str] = mapped_column(String(16), default="empty", index=True)  # empty|filled|scheduled|published|cancelled
    content_piece_id: Mapped[int | None] = mapped_column(ForeignKey("marketing_content.id", ondelete="SET NULL"), nullable=True, index=True)
    note: Mapped[str] = mapped_column(String(512), default="")

    __table_args__ = (
        Index("ix_calendar_slot_campaign_date", "campaign_id", "slot_date"),
    )


class ContentIdea(TimestampMixin, Base):
    """A content topic harvested from real demand signals (fresh opportunities, active keywords) or
    entered by a human. Ideas are a *backlog* only: producing a piece from an idea runs it through the
    same local engine + quality gate + human-approval gate as any other draft, so an idea can never
    publish itself or smuggle in an unverified claim. Deduplicated on (source, source_ref)."""

    __tablename__ = "marketing_content_ideas"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    summary: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(32), default="manual", index=True)  # manual|opportunity|keyword
    source_ref: Mapped[str] = mapped_column(String(128), default="", index=True)    # opportunity id / keyword text
    category: Mapped[str] = mapped_column(String(128), default="")
    channel_key: Mapped[str] = mapped_column(String(64), default="")
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)      # new|queued|used|dismissed
    priority: Mapped[int] = mapped_column(Integer, default=0)
    tags: Mapped[list] = mapped_column(JSON, default=list)

    __table_args__ = (
        UniqueConstraint("source", "source_ref", name="uq_content_idea_source_ref"),
        Index("ix_content_idea_status_source", "status", "source"),
    )


# Scoring weights stored in AppSetting under key "scoring_weights" with defaults from spec §11.
DEFAULT_SCORING_WEIGHTS = {
    "service_compatibility": 25,
    "technical_feasibility": 20,
    "business_potential": 20,
    "requirement_clarity": 10,
    "budget_attractiveness": 10,
    "competition_timing": 10,
    "credibility": 5,
}

SCORE_CLASSIFICATIONS = [
    (85, 100, "excellent", "فرصت عالی"),
    (70, 84, "high", "اولویت بالا"),
    (50, 69, "moderate", "اولویت متوسط"),
    (30, 49, "low", "اولویت پایین"),
    (0, 29, "unsuitable", "نامناسب"),
]
