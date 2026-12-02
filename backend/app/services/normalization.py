"""Persian/English text, Jalali date, and currency normalization (spec §8).

Also converts Arabic/Persian digit and letter variants, ZWNJ, and Persian currency amounts
(تومان/ریال/میلیون) into standard numeric values.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

ARABIC_TO_PERSIAN = str.maketrans({
    "ك": "ک", "ي": "ی", "ة": "ه", "ۀ": "ه",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
})

STOPWORDS = set("""
و یا یک که این آن از به در با برای روی تا است هستند بود شدن کرد کردند دارد دارند
می خواهد می خواهیم ما شما آنها او ایشان نیز هر هیچ بیشتر بسیار کمتر همه هیچکدام
لطفا سلام وقت بخیر روز پروژه های هایی هایت
a an the of to in for and or is are was were be been on with at by from
""".split())


def normalize_text(text: str) -> str:
    """Normalize for dedup/matching: unify letters/digits, ZWNJ, whitespace, lowercase."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(ARABIC_TO_PERSIAN)
    text = text.replace("\u200c", " ").replace("\u200f", "")  # ZWNJ, RLM
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)  # Arabic diacritics
    text = text.lower()
    text = re.sub(r"[^\w\s/.-]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text: str) -> list[str]:
    return [w for w in normalize_text(text).split() if w and w not in STOPWORDS and len(w) > 1]


def title_signature(title: str) -> str:
    """Stable signature for title-based dedup: sorted unique content tokens."""
    tokens = sorted(set(tokenize(title)))
    return " ".join(tokens)


def jdigit_to_int(s: str) -> int | None:
    s = s.translate(ARABIC_TO_PERSIAN)
    m = re.match(r"^[\d,]+$", s.strip())
    return int(s.replace(",", "")) if m else None


def parse_persian_amount(text: str) -> float | None:
    """Parse amounts like '۱۵۰ میلیون تومان', '2,500,000 ریال', '۸۰-۱۵۰ میلیون'."""
    if not text:
        return None
    t = text.translate(ARABIC_TO_PERSIAN)
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*(میلیون|میلیارد|هزار)?", t)
    if not m:
        return None
    try:
        value = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    mult = {"میلیون": 1_000_000, "میلیارد": 1_000_000_000, "هزار": 1_000}.get(m.group(2) or "", 1)
    return value * mult


def normalize_budget(budget_min, budget_max, text: str = "") -> tuple[float | None, float | None, str]:
    if budget_min is None and budget_max is None and text:
        t = text.translate(ARABIC_TO_PERSIAN)
        mult = {"میلیون": 1_000_000, "میلیارد": 1_000_000_000, "هزار": 1_000}
        amounts: list[float] = []
        # 1) range with a shared trailing multiplier, e.g. "۸۰ تا ۱۵۰ میلیون" -> 80M..150M
        for m in re.finditer(
            r"([\d,]+(?:\.\d+)?)\s*(?:تا|الی|-|–)\s*([\d,]+(?:\.\d+)?)\s*(میلیون|میلیارد|هزار)", t
        ):
            factor = mult.get(m.group(3), 1)
            try:
                amounts.append(float(m.group(1).replace(",", "")) * factor)
                amounts.append(float(m.group(2).replace(",", "")) * factor)
            except ValueError:
                continue
        # 2) otherwise, each number together with its adjacent multiplier
        if not amounts:
            for m in re.finditer(r"[\d,]+(?:\.\d+)?\s*(?:میلیون|میلیارد|هزار)?", t):
                a = parse_persian_amount(m.group(0))
                if a:
                    amounts.append(a)
        amounts = [a for a in amounts if a >= 100_000]  # ignore tiny/irrelevant numbers
        if amounts:
            budget_min, budget_max = min(amounts), max(amounts)
    return budget_min, budget_max, "IRR"


def parse_jalali(datestr: str) -> datetime | None:
    """Parse Jalali date strings like 1403/09/11 or ۱۴۰۳-۰۹-۱۱ into UTC datetime."""
    if not datestr:
        return None
    s = datestr.translate(ARABIC_TO_PERSIAN).strip()
    m = re.match(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", s)
    if not m:
        return None
    try:
        import jdatetime

        jd = jdatetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        g = jd.togregorian()
        return datetime(g.year, g.month, g.day, tzinfo=timezone.utc)
    except Exception:
        return None


def parse_any_date(value) -> datetime | None:
    """Best-effort datetime parsing for values coming from heterogeneous sources."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    s = str(value).strip()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        pass
    jd = parse_jalali(s)
    if jd:
        return jd
    for fmt in ("%Y/%m/%d", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def clean_html_text(html: str) -> str:
    from bs4 import BeautifulSoup

    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
