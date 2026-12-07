"""Pytest configuration. Sets a throwaway SQLite DB and disables the scheduler BEFORE any app
module is imported (the engine is bound to settings.database_url at import time)."""
from __future__ import annotations

import asyncio
import os
import pathlib
import tempfile

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="faya_tests_"))
os.environ["FAYA_DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["FAYA_SCHEDULER_ENABLED"] = "false"
os.environ["FAYA_SECRET_KEY"] = "pytest-secret-key-0123456789abcdef"
os.environ["FAYA_ENVIRONMENT"] = "test"
# Pin the bootstrap admin so the suite never depends on whoever's creds are in backend/.env.
os.environ["FAYA_BOOTSTRAP_ADMIN_USERNAME"] = "admin"
os.environ["FAYA_BOOTSTRAP_ADMIN_PASSWORD"] = "FayaTest@123!"
os.environ["FAYA_BOOTSTRAP_ADMIN_EMAIL"] = "admin@fayatech.local"

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db.base import Base, SessionLocal, engine, init_db  # noqa: E402
from app.db.seed import seed  # noqa: E402


def arun(coro):
    """Run an async coroutine to completion inside a synchronous test."""
    return asyncio.run(coro)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    init_db()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    """Fresh, seeded, isolated schema for every test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    # Adapters live in a process-global registry; forget the ones a previous test installed so a
    # connector deleted with the schema cannot leave a task dispatchable.
    from app.services import coding_agent

    coding_agent.reset_registry()
    session = SessionLocal()
    seed(session)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def admin_user(db):
    from app.db.models import User
    return db.scalar(select(User).where(User.role == "admin").limit(1))


@pytest.fixture
def test_source(db):
    """The TEST-ONLY adapter source, enabled for discovery."""
    from app.db.models import Source
    src = db.scalar(select(Source).where(Source.key == "test_adapter"))
    src.is_enabled = True
    db.commit()
    return src


def make_opportunity(db, source, *, title="طراحی سایت فروشگاهی", description="نیاز به طراحی سایت داریم",
                     url="https://example.com/p/1", external_ref="ref-1", budget_min=None,
                     budget_max=None, score=None, stage="newly_discovered", proposal_count=None):
    from app.db.models import Opportunity
    from app.services.normalization import normalize_text
    opp = Opportunity(
        source_id=source.id, external_ref=external_ref, title=title,
        title_normalized=normalize_text(title), description_raw=description,
        description_normalized=normalize_text(description), url=url,
        budget_min=budget_min, budget_max=budget_max, currency="IRR",
        score=score, stage=stage, proposal_count=proposal_count,
    )
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return opp
