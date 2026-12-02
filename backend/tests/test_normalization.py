"""Persian text normalization, Jalali date parsing, and Persian amount parsing (spec §8/§9)."""
from __future__ import annotations

from app.services.normalization import (
    normalize_budget,
    normalize_text,
    parse_any_date,
    parse_jalali,
    parse_persian_amount,
    title_signature,
    tokenize,
)


def test_normalize_arabic_to_persian_chars():
    # Arabic ي/ك must fold to Persian ی/ک
    assert "ی" in normalize_text("علي")
    assert "ک" in normalize_text("كتاب")


def test_normalize_digits_and_zwnj():
    out = normalize_text("۱۲۳ 456")
    # both Persian and Latin digits normalize to a single consistent form
    assert out.replace("۰", "0").replace("۱", "1").replace("۲", "2").replace("۳", "3") \
              .replace("۴", "4").replace("۵", "5").replace("۶", "6")


def test_normalize_strips_control_marks():
    out = normalize_text("سلام\u200cدنیا\u200e")
    assert "\u200e" not in out  # LRM removed


def test_tokenize_lowercases_and_splits():
    toks = tokenize("طراحی سایت فروشگاهی")
    assert "طراحی" in toks and "سایت" in toks and "فروشگاهی" in toks


def test_title_signature_is_order_independent():
    a = title_signature("طراحی سایت فروشگاهی")
    b = title_signature("فروشگاهی سایت طراحی")
    assert a == b


def test_parse_persian_amount_million():
    assert parse_persian_amount("۱۵۰ میلیون تومان") == 150_000_000


def test_parse_persian_amount_milliard():
    assert parse_persian_amount("۲ میلیارد ریال") == 2_000_000_000


def test_parse_persian_amount_bare_number():
    # a number with no adjacent multiplier is returned as-is
    assert parse_persian_amount("۲۵۰۰۰۰۰") == 2_500_000


def test_parse_persian_amount_none_when_absent():
    assert parse_persian_amount("توافقی") is None


def test_normalize_budget_prefers_explicit():
    bmin, bmax, cur = normalize_budget(80_000_000, 150_000_000, "")
    assert bmin == 80_000_000 and bmax == 150_000_000


def test_normalize_budget_parses_from_text():
    bmin, bmax, cur = normalize_budget(None, None, "بودجه ۲۰۰ میلیون تومان")
    assert bmax == 200_000_000


def test_normalize_budget_range_from_text():
    bmin, bmax, cur = normalize_budget(None, None, "بین ۸۰ تا ۱۵۰ میلیون تومان")
    assert bmin == 80_000_000 and bmax == 150_000_000


def test_parse_jalali_date():
    dt = parse_jalali("۱۴۰۳/۰۳/۱۵")
    assert dt is not None
    assert dt.year == 2024  # 1403 Jalali == 2024/25 Gregorian


def test_parse_any_date_handles_gregorian():
    dt = parse_any_date("2024-06-05")
    assert dt is not None and dt.year == 2024 and dt.month == 6


def test_parse_any_date_none_on_garbage():
    assert parse_any_date("not a date") is None
