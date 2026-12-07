"""The bootstrap admin must never fall back to a repository-shipped password.

Stage: credential hygiene. An unset password generates a random secret into a gitignored file, so a
fresh deploy on a public VPS cannot be logged into with a value anyone can read from the repo.
"""
from __future__ import annotations

import pathlib

from app.core.config import settings
from app.core.security import verify_password
from app.db import seed as seed_module


def _unset(monkeypatch, tmp_path: pathlib.Path):
    monkeypatch.setattr(settings, "bootstrap_admin_password", "")
    import app.core.config as config_module

    monkeypatch.setattr(config_module, "BASE_DIR", tmp_path)


def test_settings_ship_no_default_admin_password():
    assert settings.model_fields["bootstrap_admin_password"].default == ""


def test_configured_password_is_used_verbatim(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "bootstrap_admin_password", "OperatorPass#2026")
    assert seed_module._bootstrap_admin_password() == "OperatorPass#2026"
    assert not (tmp_path / "data" / "bootstrap_admin_credentials.txt").exists()


def test_blank_or_whitespace_password_counts_as_unset(monkeypatch, tmp_path):
    _unset(monkeypatch, tmp_path)
    monkeypatch.setattr(settings, "bootstrap_admin_password", "   ")
    generated = seed_module._bootstrap_admin_password()
    assert generated.strip() != ""


def test_unset_password_generates_a_secret_and_file(monkeypatch, tmp_path):
    _unset(monkeypatch, tmp_path)
    generated = seed_module._bootstrap_admin_password()
    assert len(generated) >= 16

    path = tmp_path / "data" / "bootstrap_admin_credentials.txt"
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert generated in text
    assert settings.bootstrap_admin_username in text
    assert "عوضش کنید" in text


def test_generated_secret_is_stable_across_reseeds(monkeypatch, tmp_path):
    """A second boot must reuse the file, otherwise the operator is locked out of the admin row."""
    _unset(monkeypatch, tmp_path)
    first = seed_module._bootstrap_admin_password()
    second = seed_module._bootstrap_admin_password()
    assert first == second


def test_fresh_seed_without_config_creates_admin_with_the_file_secret(monkeypatch, db, tmp_path):
    from sqlalchemy import delete, select

    from app.db.models import User

    db.execute(delete(User))
    db.commit()
    _unset(monkeypatch, tmp_path)
    monkeypatch.setattr(settings, "bootstrap_admin_username", "freshadmin")
    generated = seed_module._bootstrap_admin_password()

    seed_module.seed(db)
    user = db.scalar(select(User).where(User.role == "admin"))
    assert user.username == "freshadmin"
    assert verify_password(generated, user.password_hash) is True
    assert verify_password("FayaTest@123!", user.password_hash) is False
