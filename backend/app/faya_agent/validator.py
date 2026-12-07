"""Syntax and structure validation for everything the builder agent emits.

A generated deliverable is only worth reviewing if it is at least mechanically sound: Python has to
compile, JSON has to parse, HTML has to declare its language and direction, and the file list has to
match what the plan promised. Each file is reported as `ok`, `needs_input` (only pending parameter
markers outstanding) or `issue` (a real defect), so the reviewer's attention goes to defects first.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

MARKER_RE = re.compile(r"⟪[^⟫]{2,80}⟫")
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SRT_BLOCK = re.compile(r"^\d+\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}\n.+", re.M | re.S)
SECRET_ASSIGN_RE = re.compile(r"(?i)^\s*(?:api[_-]?key|token|secret|password)\s*=\s*\S+")


class _TagBalance(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.unbalanced: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                continue
        else:
            self.unbalanced.append(tag)


def _balanced(text: str) -> bool:
    """Brace/paren balance that ignores string literals well enough for generated sources."""
    cleaned = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', text)
    for opener, closer in (("{", "}"), ("(", ")")):
        if cleaned.count(opener) != cleaned.count(closer):
            return False
    return True


def _check_python(path: str, content: str) -> list[str]:
    try:
        compile(content, path, "exec")
    except SyntaxError as exc:
        return [f"خطای نگارشی پایتون در خط {exc.lineno}: {exc.msg}"]
    return []


def _check_node(content: str) -> list[str]:
    node = shutil.which("node")
    if not node:
        return []  # no toolchain — balance check still runs below
    issues: list[str] = []
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as fh:
            fh.write(content)
            tmp = Path(fh.name)
        try:
            proc = subprocess.run([node, "--check", str(tmp)], capture_output=True, text=True, timeout=30)
            if proc.returncode != 0:
                issues.append((proc.stderr or "node --check failed").strip().splitlines()[-1][:200])
        finally:
            tmp.unlink(missing_ok=True)
    except (OSError, subprocess.SubprocessError) as exc:
        issues.append(f"امکان اجرای بررسی جاوااسکریپت نبود: {type(exc).__name__}")
    return issues


def _check_html(content: str) -> list[str]:
    issues: list[str] = []
    lowered = content.lower()
    if "<!doctype html" not in lowered:
        issues.append("فایل doctype ندارد")
    if 'lang="fa"' not in lowered or 'dir="rtl"' not in lowered:
        issues.append("مشخصه lang=\"fa\" یا dir=\"rtl\" روی <html> ست نشده است")
    parser = _TagBalance()
    try:
        parser.feed(content)
    except Exception as exc:  # noqa: BLE001 — malformed markup is what we are looking for
        issues.append(f"پارس HTML ناموفق بود: {type(exc).__name__}")
    if parser.stack:
        issues.append("برچسب‌های بسته‌نشده: " + ", ".join(sorted(set(parser.stack))[:8]))
    if parser.unbalanced:
        issues.append("برچسب‌های بی‌آغاز: " + ", ".join(sorted(set(parser.unbalanced))[:8]))
    return issues


def _check_srt(content: str) -> list[str]:
    blocks = [b for b in content.strip().split("\n\n") if b.strip()]
    if not blocks:
        return ["فایل زیرنویس خالی است"]
    if not SRT_BLOCK.search(blocks[0].strip() + "\n"):
        return ["قالب زمان‌بندی SRT رعایت نشده است"]
    return []


def _check_sql(content: str) -> list[str]:
    """Execute the schema against an in-memory SQLite so bad identifiers fail here, not on site."""
    if "CREATE TABLE" not in content.upper():
        return ["هیچ جدولی در طرح پایگاه‌داده تعریف نشده است"]
    import sqlite3

    try:
        conn = sqlite3.connect(":memory:")
        try:
            conn.executescript(content)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return [f"طرح پایگاه‌داده در SQLite اجرا نشد: {exc}"]
    return []


def _check_env(content: str) -> list[str]:
    issues = []
    for line in content.splitlines():
        m = SECRET_ASSIGN_RE.match(line)
        if m and not line.split("=", 1)[1].strip():
            continue
        if m:
            issues.append(f"مقدار حساس در فایل نمونه ثبت شده است: {line.split('=', 1)[0].strip()}")
    return issues


def check_file(path: str, content: str) -> dict:
    """Validate one emitted file and classify it."""
    issues: list[str] = []
    if not content.strip():
        issues.append("فایل خالی است")
    markers = len(MARKER_RE.findall(content))
    suffix = Path(path).suffix.lower()

    if suffix == ".py":
        issues += _check_python(path, content)
    elif suffix in (".js",):
        issues += _check_node(content)
    elif suffix in (".json",):
        try:
            json.loads(content)
        except json.JSONDecodeError as exc:
            issues.append(f"JSON نامعتبر: {exc.msg}")
    elif suffix in (".html", ".htm"):
        issues += _check_html(content)
    elif suffix == ".srt":
        issues += _check_srt(content)
    elif suffix == ".env" or Path(path).name == ".env.example":
        issues += _check_env(content)
    elif suffix in (".dart", ".php", ".css", ".scss"):
        if not _balanced(content):
            issues.append("آکولاد‌ها متوازن نیستند")
        if suffix == ".php" and "<?" not in content:
            issues.append("فایل PHP هیچ تگ PHP ندارد")
    elif suffix in (".yaml", ".yml"):
        if "\t" in content:
            issues.append("فایل YAML دارای tab است")
    elif suffix == ".sql":
        issues += _check_sql(content)

    status = "issue" if issues else ("needs_input" if markers else "ok")
    return {"path": path, "bytes": len(content.encode("utf-8")), "markers": markers,
            "status": status, "issues": issues}


def validate(files: dict[str, str], promised: tuple[str, ...] = ()) -> dict:
    """Validate a whole deliverable set and compare against the paths the plan promised."""
    results = [check_file(p, c) for p, c in files.items()]
    unsafe = [p for p in files if p.startswith("/") or ".." in Path(p).parts]
    for p in unsafe:
        results.append({"path": p, "bytes": 0, "markers": 0, "status": "issue",
                        "issues": ["مسیر فایل امن نیست"]})
    by_path = {r["path"]: r for r in results}
    missing_planned = [pp for pp in promised if not _covers(pp, by_path)]
    summary = {
        "files": results,
        "counts": {
            "total": len(results),
            "ok": sum(1 for r in results if r["status"] == "ok"),
            "needs_input": sum(1 for r in results if r["status"] == "needs_input"),
            "issue": sum(1 for r in results if r["status"] == "issue"),
        },
        "planned_missing": missing_planned,
        "markers_total": sum(r["markers"] for r in results),
    }
    summary["clean"] = summary["counts"]["issue"] == 0 and not missing_planned
    return summary


def _covers(pattern: str, by_path: dict[str, dict]) -> bool:
    """A planned path may be parameterised (wp-content/themes/{theme}/style.css) or exact."""
    if "{" not in pattern:
        return pattern in by_path
    rx = re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", re.escape(pattern).replace(r"\{", "{").replace(r"\}", "}")) + "$")
    return any(rx.match(p) for p in by_path)
