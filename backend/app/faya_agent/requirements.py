"""Requirement extraction for the local builder agent.

Turns an approved build brief (Persian text plus the project payload) into a `BuildContext`:
a branch, the parameters that could actually be read, and the parameters that are still missing.

Nothing here guesses business facts. A value is resolved only when it is present in the brief or is a
technical default declared in the catalog; everything else stays pending and is rendered into the
deliverable as a marked placeholder, so the human reviewer sees exactly what still needs the client.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.faya_agent.catalog import BRANCHES, Branch, PRIORITY, Param
from app.services.normalization import normalize_text

# Brand/service pages appear in real briefs with these lead-ins; matching is deterministic.
_BRAND_RE = re.compile(r"(?:برند|شرکت|نام شرکت|سازمان|کارفرما)\s*[:—\-]?\s*([^\n،.]{2,60})")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]{2,}")
_PHONE_RE = re.compile(r"(?:\+?98|0)\s?9\d{2}[\s-]?\d{3}[\s-]?\d{4}")
_URL_RE = re.compile(r"(?:https?://)?(?:[\w-]+\.)+(?:ir|com|net|org|io)(?:/[\w./?=&%-]*)?")
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
_DURATION_RE = re.compile(r"(\d{1,3})\s*(?:ثانیه|ثانیه ای|ثانیه‌ای|دقیقه|دقیقه ای)")
_BUDGET_RE = re.compile(r"(?:بودجه|قیمت|مبلغ)\s*[:—\-]?\s*([\d.,]+\s*(?:تومان|ریال|میلیون|میلیارد)?)")
_COLOR_WORDS = ("قرمز", "آبی", "سبز", "زرد", "نارنجی", "بنفش", "طوسی", " خاکستری", "مشکی", "سفید", "فیروزه ای", "سرمه ای")
_SECTION_WORDS = ("صفحه", "صفحات", "بخش", "قسمت", "ماژول", "پرده")

# Phrases that name a platform unambiguously: one hit outweighs several generic web mentions.
DECISIVE = {
    "وردپرس", "wordpress", "ووکامرس", "woocommerce", "crm", "erp", "تیزر", "موشن",
    "اپلیکیشن", "اندروید", "flutter", "react native", "فروشگاه", "ربات", "چت‌بات", "چت بات",
}

# A service name from the sales catalog mapped onto a build branch.
SERVICE_TO_BRANCH = {
    "طراحی سایت وردپرسی": "wordpress",
    "فروشگاه اینترنتی": "ecommerce",
    "سیستم CRM": "crm",
    "سیستم ERP": "erp",
    "سیستم حسابداری و مالی": "erp",
    "توسعه اپلیکیشن اندروید و iOS": "mobile_app",
    "توسعه وب‌سایت اختصاصی": "custom_site",
    "توسعه وب اپلیکیشن": "custom_site",
    "ربات تلگرام": "automation",
    "اتوماسیون هوش مصنوعی": "automation",
    "اتوماسیون فرآیندهای کسب‌وکار": "automation",
    "دستیار هوشمند": "automation",
    "پلتفرم‌های سازمانی": "custom_app",
    "توسعه نرم‌افزار اختصاصی": "custom_app",
    "نرم‌افزار صنعتی و تولید": "custom_app",
    "دیجیتال مارکتینگ": "teaser",
    "سئو": "teaser",
}

# Phrases that mean "this is marketing/video work" more strongly than "this is a web build".
_TEASER_OVERRIDE = ("تیزر", "موشن گرافیک", "تیزر تبلیغاتی", "بنر تبلیغاتی", "کلیپ")


@dataclass
class BuildContext:
    task_code: str
    project_title: str
    branch: str
    params: dict[str, str] = field(default_factory=dict)
    pending: list[dict] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)
    deliverables: list[dict] = field(default_factory=list)
    milestones: list[dict] = field(default_factory=list)
    summary: str = ""
    notes: list[str] = field(default_factory=list)

    def value(self, key: str) -> str:
        """Resolved value, or a marked placeholder that a reviewer must replace."""
        v = self.params.get(key)
        if v:
            return v
        label = next((p.label_fa for p in self.branch_def().params if p.key == key), key)
        return f"⟪مقدار لازم: {label}⟫"

    def optional(self, key: str, default: str = "") -> str:
        return self.params.get(key) or default

    def branch_def(self) -> Branch:
        return BRANCHES[self.branch]

    @property
    def pending_markers(self) -> int:
        return len(self.pending)

    def is_rtl(self) -> bool:
        return True


def classify(text_raw: str, services: list[str] | None = None) -> tuple[str, dict[str, int]]:
    """Pick the build branch from trigger counts; marketing/video wording wins over generic web wording."""
    t = normalize_text(text_raw or "")
    scores: dict[str, int] = {}
    for key, branch in BRANCHES.items():
        for trig in branch.triggers:
            tn = normalize_text(trig)
            if not tn:
                continue
            if tn in t:
                weight = 6 if tn in DECISIVE else (2 if len(tn.split()) > 1 else 1)
                scores[key] = scores.get(key, 0) + weight

    for svc in services or []:
        mapped = SERVICE_TO_BRANCH.get(svc.strip())
        if mapped:
            scores[mapped] = scores.get(mapped, 0) + 3

    if any(normalize_text(w) in t for w in _TEASER_OVERRIDE):
        scores["teaser"] = scores.get("teaser", 0) + 4

    if not scores:
        return "custom_app", scores
    best = max(scores.values())
    for key in PRIORITY:                      # deterministic tie-break
        if scores.get(key) == best:
            return key, scores
    return "custom_app", scores


def _findall(pattern: re.Pattern, text: str) -> list[str]:
    return [m.group(0).strip() for m in pattern.finditer(text or "")]


def _split_list(raw: str) -> list[str]:
    parts = [p.strip(" .-—*") for p in re.split(r"[،,\n؛;|]+", raw or "")]
    return [p for p in parts if p]


def _sections_from(text: str, limit: int = 12) -> list[str]:
    """Named sections/pages mentioned in the brief, e.g. «صفحات: خانه، خدمات، تماس»."""
    out: list[str] = []
    for word in _SECTION_WORDS:
        for m in re.finditer(rf"{word}[^\s،.]{{0,6}}\s*[:—\-]\s*([^\n]{{2,180}})", text or ""):
            out.extend(_split_list(m.group(1)))
    seen: list[str] = []
    for s in out:
        if s and s not in seen:
            seen.append(s)
    return seen[:limit]


def extract(branch_key: str, *, task_code: str, project_title: str, brief: str, payload: dict) -> BuildContext:
    """Build the parameter set for one branch out of the brief text and the project payload."""
    payload = payload or {}
    text_raw = "\n".join(filter(None, [
        project_title,
        payload.get("summary") or "",
        brief or "",
        "، ".join(payload.get("deliverables_titles") or []),
    ]))
    t = normalize_text(text_raw)
    branch = BRANCHES[branch_key]

    params: dict[str, str] = {}
    sources: dict[str, str] = {}

    def put(key: str, value: str | None, source: str) -> None:
        if value and key not in params:
            params[key] = value.strip()
            sources[key] = source

    # Values that live on the project record are authoritative; text extraction only fills gaps.
    put("project_name", payload.get("title") or project_title, "عنوان پروژه")
    put("brand_name", payload.get("customer_name"), "نام کارفرما")
    if not params.get("brand_name"):
        m = _BRAND_RE.search(text_raw)
        put("brand_name", m.group(1).strip() if m else "", "متن بریف")
    put("brand_name", params.get("project_name"), "عنوان پروژه (جایگزین)")

    emails = _findall(_EMAIL_RE, text_raw)
    phones = _findall(_PHONE_RE, text_raw)
    contact = " / ".join(filter(None, [emails[0] if emails else "", phones[0] if phones else ""]))
    put("contact_channel", contact, "متن بریف")

    colors = _findall(_HEX_RE, text_raw) or [w.strip() for w in _COLOR_WORDS if w.strip() in text_raw]
    put("primary_color", colors[0] if colors else "", "متن بریف")

    put("currency", payload.get("currency_label") or ("تومان" if "تومان" in t else "ریال" if "ریال" in t else ""), "بریف/پروژه")

    dm = _DURATION_RE.search(text_raw)
    put("duration_seconds", dm.group(1) if dm else "", "متن بریف")
    budget = _findall(_BUDGET_RE, text_raw)
    put("budget", budget[0] if budget else "", "متن بریف")

    site = next((u for u in _findall(_URL_RE, text_raw) if not u.split("/")[-1].count(".")), "")
    put("domain", site, "متن بریف")
    put("contact_email", emails[0] if emails else "", "متن بریف")
    put("contact_phone", phones[0] if phones else "", "متن بریف")

    deliverables = [d for d in (payload.get("deliverables") or []) if isinstance(d, dict)]
    titles = [str(d.get("title") or "").strip() for d in deliverables]
    titles = [x for x in titles if x]
    sections = _sections_from(text_raw)
    pages = titles or sections
    put("pages", "، ".join(pages), "اقلام قابل‌تحویل" if titles else "متن بریف")
    put("screens", "، ".join(pages), "اقلام قابل‌تحویل")
    put("modules", "، ".join(pages or sections), "اقلام قابل‌تحویل" if titles else "متن بریف")
    put("catalog", "، ".join(pages or sections), "اقلام قابل‌تحویل")
    put("pipeline_stages", "، ".join(_split_list(_label_after(t, ("قیف", "مراحل")))), "متن بریف")
    put("flows", "، ".join(_split_list(_label_after(t, ("سناریو", "دستور")))), "متن بریف")
    put("platform", "تلگرام" if "تلگرام" in t else ("وب" if "وب" in t else ""), "متن بریف")
    put("platforms", "، ".join([x for x, kw in (("اندروید", "اندروید"), ("iOS", "ios")) if x in t or kw in t]), "متن بریف")
    put("theme_slug", _slug(params.get("brand_name") or params.get("project_name") or "faya-theme"), "ساخته‌شده از نام برند")

    for key, (default, technical) in {
        "tone": ("فناورانه و مطمئن", True),
        "has_admin": ("بله", True),
        "currency": ("تومان", True),
        "duration_seconds": ("20", True),
    }.items():
        if not params.get(key) and default:
            params[key] = default
            sources[key] = "پیش‌فرض فنی" if technical else ""

    pending: list[dict] = []
    for p in branch.params:
        if p.required and not params.get(p.key):
            pending.append({"key": p.key, "label_fa": p.label_fa, "question_fa": p.question()})
        elif not p.required and not params.get(p.key) and p.defaulted:
            params[p.key] = p.defaulted
            sources[p.key] = "پیش‌فرض فنی"

    return BuildContext(
        task_code=task_code or "TASK",
        project_title=project_title or "",
        branch=branch_key,
        params=params,
        pending=pending,
        sources=sources,
        deliverables=deliverables,
        milestones=[m for m in (payload.get("milestones") or []) if isinstance(m, dict)],
        summary=str(payload.get("summary") or ""),
    )


def _label_after(text: str, needles: tuple[str, ...]) -> str:
    for n in needles:
        m = re.search(rf"{n}[^\s،.]{{0,6}}\s*[:—\-]\s*([^\n]{{2,160}})", text or "")
        if m:
            return m.group(1)
    return ""


def slug(text: str) -> str:
    return _slug(text)


def _slug(text: str) -> str:
    ascii_part = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return ascii_part[:40] or "faya-project"


def params_for_docs(ctx: BuildContext) -> list[dict]:
    """Every declared parameter with its resolved value, source, and pending status — for PARAMS.md."""
    rows: list[dict] = []
    for p in ctx.branch_def().params:
        rows.append({
            "key": p.key,
            "label_fa": p.label_fa,
            "value": ctx.params.get(p.key, ""),
            "source": ctx.sources.get(p.key, ""),
            "pending": bool(p.required and not ctx.params.get(p.key)),
            "question_fa": p.question() if (p.required and not ctx.params.get(p.key)) else "",
        })
    extra = [k for k in ctx.params if k not in {p.key for p in ctx.branch_def().params}]
    for k in sorted(extra):
        rows.append({"key": k, "label_fa": k, "value": ctx.params[k], "source": ctx.sources.get(k, ""),
                     "pending": False, "question_fa": ""})
    return rows


def param_lines(ctx: BuildContext, param: Param) -> str:
    return f"- {param.label_fa}: {ctx.value(param.key)}"
