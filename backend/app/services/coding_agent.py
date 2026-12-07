"""HTTP connector for an external coding agent — the adapter the dispatch gate waits for.

An operator registers a base URL + token in the admin panel; this module turns that row into the
callable `app.services.agent_dispatch` expects. Two outbound calls exist, both thin:

- health: `GET {base}{health_path}` — does the endpoint answer at all.
- dispatch: `POST {base}{dispatch_path}` with the approved brief — the remote agent must acknowledge
  with a JSON body carrying an id, which is stored on the task as `result_ref`.

Nothing here invents progress: if the remote does not answer, the task is not marked dispatched and
the connector stores the real error. The token is decrypted only into the outbound header and is
never returned by an endpoint or written to a log.
"""
from __future__ import annotations

import urllib.parse

from sqlalchemy import select

from app.core.security import decrypt_secret
from app.db.models import CodingAgent

ALLOWED_SCHEMES = ("http", "https")


class ConnectorError(RuntimeError):
    """The connector is unusable (bad URL, no token) or the remote agent refused the work."""


def endpoint(cfg: CodingAgent, path: str) -> str:
    parsed = urllib.parse.urlsplit((cfg.base_url or "").strip())
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.netloc:
        raise ConnectorError("آدرس ایجنت باید با http:// یا https:// شروع شود")
    return parsed._replace(query="", fragment="").geturl().rstrip("/") + "/" + (path or "").lstrip("/")


def auth_headers(cfg: CodingAgent) -> dict:
    token = decrypt_secret(cfg.encrypted_token) if cfg.encrypted_token else ""
    if not token:
        raise ConnectorError("توکن این ایجنت ثبت نشده است")
    return {"Authorization": f"Bearer {token}", "Accept": "application/json"}


def _request(method: str, url: str, *, headers: dict, json: dict | None, timeout: int):
    """Single seam for outbound calls, so tests can stand in for the wire."""
    from app.services.http_client import sync_client

    with sync_client(timeout=timeout, follow_redirects=False) as client:
        return client.request(method, url, headers=headers, json=json)


def check(cfg: CodingAgent) -> dict:
    """{'ok': bool, 'detail': str} from the connector's own health endpoint."""
    try:
        resp = _request("GET", endpoint(cfg, cfg.health_path), headers=auth_headers(cfg),
                        json=None, timeout=max(3, cfg.timeout_seconds))
    except ConnectorError as exc:
        return {"ok": False, "detail": str(exc)}
    except Exception as exc:  # refused / timeout / DNS — report what actually happened
        return {"ok": False, "detail": f"خطای اتصال: {type(exc).__name__}"}
    if 200 <= resp.status_code < 300:
        return {"ok": True, "detail": f"endpoint سلامت با کد {resp.status_code} پاسخ داد"}
    return {"ok": False, "detail": f"endpoint سلامت با کد {resp.status_code} پاسخ داد"}


def _ref_from(body: object) -> str:
    if isinstance(body, dict):
        for key in ("ref", "id", "task_id", "taskId", "job_id"):
            value = body.get(key)
            if value not in (None, ""):
                return str(value)[:512]
    return ""


def dispatch(cfg: CodingAgent, payload: dict) -> dict:
    """Send one approved brief. Raises ConnectorError unless the remote agent acknowledged with an id."""
    payload = payload or {}
    body = {
        "code": payload.get("code") or payload.get("project_code") or "",
        "title": payload.get("title") or "",
        "brief": payload.get("brief") or "",
        "payload": {k: v for k, v in payload.items() if k not in ("brief",)},
    }
    try:
        resp = _request("POST", endpoint(cfg, cfg.dispatch_path), headers=auth_headers(cfg),
                        json=body, timeout=max(10, cfg.timeout_seconds))
    except ConnectorError:
        raise
    except Exception as exc:
        raise ConnectorError(f"ایجنت پاسخ نداد ({type(exc).__name__})") from exc
    if not 200 <= resp.status_code < 300:
        raise ConnectorError(f"ایجنت با کد {resp.status_code} رد کرد")
    try:
        parsed = resp.json()
    except Exception:
        parsed = None
    ref = _ref_from(parsed)
    if not ref:
        raise ConnectorError("ایجنت شناسه تسک برنگرداند؛ ارجاع تأیید‌نشده محسوب می‌شود")
    return {"ref": ref}


def is_usable(cfg: CodingAgent) -> bool:
    if not (cfg.is_enabled and cfg.encrypted_token):
        return False
    try:
        endpoint(cfg, cfg.dispatch_path)
    except ConnectorError:
        return False
    return True


def connector_ready(db, agent_key: str) -> bool:
    """True when an enabled, correctly configured connector exists for this agent kind."""
    cfg = _enabled_connector(db, agent_key)
    return cfg is not None and is_usable(cfg)


def _enabled_connector(db, agent_key: str):
    return db.scalar(select(CodingAgent).where(CodingAgent.agent_key == agent_key,
                                              CodingAgent.is_enabled.is_(True)).limit(1))


# Keys this module installed into agent_dispatch's registry. Tracked so a connector that is deleted
# or disabled cannot leave a live adapter behind pointing at a row that no longer exists.
_REGISTERED: set[str] = set()


def sync_registry(db) -> list[str]:
    """Register an adapter for every enabled connector and drop the ones this module installed.

    Dispatch stays honest because a task can only reach `dispatched` when its `agent_kind` matches a
    connector the operator configured, enabled, and gave a usable URL + token."""
    from app.services.agent_dispatch import register_adapter, unregister_adapter

    active: list[str] = []
    for cfg in db.scalars(select(CodingAgent).order_by(CodingAgent.id)).all():
        if not is_usable(cfg):
            continue
        agent_key = cfg.agent_key
        register_adapter(agent_key, lambda payload, k=agent_key: _dispatch_by_key(db, k, payload))
        active.append(agent_key)
    for key in sorted(_REGISTERED - set(active)):
        unregister_adapter(key)
    _REGISTERED.clear()
    _REGISTERED.update(active)
    return active


def reset_registry() -> None:
    """Forget what this module installed (used when the database is rebuilt, e.g. in tests)."""
    from app.services.agent_dispatch import unregister_adapter

    for key in sorted(_REGISTERED):
        unregister_adapter(key)
    _REGISTERED.clear()


def _dispatch_by_key(db, agent_key: str, payload: dict) -> dict:
    cfg = db.scalar(select(CodingAgent).where(CodingAgent.agent_key == agent_key,
                                             CodingAgent.is_enabled.is_(True)))
    if cfg is None:
        raise ConnectorError("ایجنت غیرفعال شده است")
    out = dispatch(cfg, payload)
    cfg.last_dispatch_ref = out["ref"]
    db.commit()
    return out
