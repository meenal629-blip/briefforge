"""Storage for saved projects and their version history.

SQLite by default (zero setup). Set DATABASE_URL to a Postgres URL for storage that survives redeploys on
hosts with an ephemeral disk (for example Render's free web service). Written with SQLAlchemy Core and
plain portable column types so both back-ends behave the same.

Every project belongs to an anonymous owner key (a random string the browser generates). There are no
accounts: whoever holds the key can read and edit; anyone holding a share token can only read."""
import json
import os
import secrets
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (Column, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine, delete,
                        func, insert, select, update)

MAX_PROJECTS_PER_OWNER = 60
MAX_VERSIONS_PER_PROJECT = 200
MAX_BRIEF_BYTES = 400_000

md = MetaData()
projects = Table(
    "projects", md,
    Column("id", String(36), primary_key=True),
    Column("owner", String(64), index=True, nullable=False),
    Column("title", String(200), nullable=False),
    Column("share_token", String(64), unique=True, nullable=True),
    Column("created_at", String(32), nullable=False),
    Column("updated_at", String(32), nullable=False),
    Column("score", Integer, nullable=False, default=0),
    Column("brief", Text, nullable=False),
)
versions = Table(
    "versions", md,
    Column("id", String(36), primary_key=True),
    Column("project_id", String(36), index=True, nullable=False),
    Column("n", Integer, nullable=False),
    Column("label", String(200), nullable=False, default=""),
    Column("created_at", String(32), nullable=False),
    Column("score", Integer, nullable=False, default=0),
    Column("brief", Text, nullable=False),
    UniqueConstraint("project_id", "n", name="uq_version_n"),
)


class NotFound(Exception):
    pass


class LimitReached(Exception):
    pass


_engine = None
_lock = threading.Lock()


def _url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    if url:
        return url
    path = os.environ.get("DB_PATH", "").strip() or str(Path(__file__).resolve().parent.parent / "data" / "briefforge.db")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path}"


def engine():
    global _engine
    with _lock:
        if _engine is None:
            url = _url()
            kw = {"pool_pre_ping": True}
            if url.startswith("sqlite"):
                kw["connect_args"] = {"check_same_thread": False}
            _engine = create_engine(url, **kw)
            md.create_all(_engine)
        return _engine


def reset_engine():
    """Used by tests to point at a fresh database."""
    global _engine
    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None


def backend() -> str:
    return "postgres" if engine().dialect.name == "postgresql" else engine().dialect.name


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dump(brief: dict) -> str:
    raw = json.dumps(brief, ensure_ascii=False)
    if len(raw.encode()) > MAX_BRIEF_BYTES:
        raise LimitReached("This brief is too large to save.")
    return raw


def _meta(row) -> dict:
    return {"id": row.id, "title": row.title, "score": row.score, "created_at": row.created_at,
            "updated_at": row.updated_at, "shared": bool(row.share_token)}


def _project_row(conn, owner: str, pid: str):
    row = conn.execute(select(projects).where(projects.c.id == pid, projects.c.owner == owner)).first()
    if not row:
        raise NotFound("Project not found")
    return row


def _next_n(conn, pid: str) -> int:
    return (conn.execute(select(func.max(versions.c.n)).where(versions.c.project_id == pid)).scalar() or 0) + 1


def _add_version(conn, pid: str, brief_json: str, score: int, label: str) -> int:
    n = _next_n(conn, pid)
    if n > MAX_VERSIONS_PER_PROJECT:
        raise LimitReached("This project has reached its version limit.")
    conn.execute(insert(versions).values(id=str(uuid.uuid4()), project_id=pid, n=n, label=label[:200],
                                         created_at=_now(), score=score, brief=brief_json))
    return n


def create_project(owner: str, brief: dict, title: str) -> dict:
    title = (title or "").strip() or "Untitled brief"
    raw, score, now, pid = _dump(brief), int(brief["clarity"]["score"]), _now(), str(uuid.uuid4())
    with engine().begin() as conn:
        count = conn.execute(select(func.count()).select_from(projects).where(projects.c.owner == owner)).scalar()
        if count >= MAX_PROJECTS_PER_OWNER:
            raise LimitReached(f"You can keep up to {MAX_PROJECTS_PER_OWNER} saved briefs. Delete one first.")
        conn.execute(insert(projects).values(id=pid, owner=owner, title=title[:200], created_at=now, updated_at=now,
                                             score=score, brief=raw))
        _add_version(conn, pid, raw, score, "Initial analysis")
    return get_project(owner, pid)


def get_project(owner: str, pid: str) -> dict:
    with engine().connect() as conn:
        row = _project_row(conn, owner, pid)
        return {**_meta(row), "share_token": row.share_token, "brief": json.loads(row.brief)}


def list_projects(owner: str) -> list[dict]:
    with engine().connect() as conn:
        rows = conn.execute(select(projects).where(projects.c.owner == owner).order_by(projects.c.updated_at.desc()))
        return [_meta(r) for r in rows]


def save_project(owner: str, pid: str, brief: dict, title: str | None, snapshot: str | None) -> dict:
    """Update the working copy. If `snapshot` is not None also record a version (skipped when nothing changed)."""
    raw, score, now = _dump(brief), int(brief["clarity"]["score"]), _now()
    with engine().begin() as conn:
        row = _project_row(conn, owner, pid)
        values = {"brief": raw, "score": score, "updated_at": now}
        if title is not None and title.strip():
            values["title"] = title.strip()[:200]
        conn.execute(update(projects).where(projects.c.id == pid).values(**values))
        if snapshot is not None:
            last = conn.execute(select(versions.c.brief).where(versions.c.project_id == pid)
                                .order_by(versions.c.n.desc()).limit(1)).scalar()
            if last != raw:
                _add_version(conn, pid, raw, score, snapshot.strip() or "Saved version")
    return get_project(owner, pid)


def delete_project(owner: str, pid: str) -> None:
    with engine().begin() as conn:
        _project_row(conn, owner, pid)
        conn.execute(delete(versions).where(versions.c.project_id == pid))
        conn.execute(delete(projects).where(projects.c.id == pid))


def list_versions(owner: str, pid: str) -> list[dict]:
    with engine().connect() as conn:
        _project_row(conn, owner, pid)
        return _version_list(conn, pid)


def _version_list(conn, pid: str) -> list[dict]:
    rows = conn.execute(select(versions.c.n, versions.c.label, versions.c.created_at, versions.c.score)
                        .where(versions.c.project_id == pid).order_by(versions.c.n))
    return [{"n": r.n, "label": r.label, "created_at": r.created_at, "score": r.score} for r in rows]


def get_version(owner: str, pid: str, n: int) -> dict:
    with engine().connect() as conn:
        _project_row(conn, owner, pid)
        return _version(conn, pid, n)


def _version(conn, pid: str, n: int) -> dict:
    row = conn.execute(select(versions).where(versions.c.project_id == pid, versions.c.n == n)).first()
    if not row:
        raise NotFound("Version not found")
    return {"n": row.n, "label": row.label, "created_at": row.created_at, "score": row.score,
            "brief": json.loads(row.brief)}


def restore_version(owner: str, pid: str, n: int) -> dict:
    with engine().begin() as conn:
        _project_row(conn, owner, pid)
        v = _version(conn, pid, n)
        raw = json.dumps(v["brief"], ensure_ascii=False)
        conn.execute(update(projects).where(projects.c.id == pid)
                     .values(brief=raw, score=v["score"], updated_at=_now()))
        _add_version(conn, pid, raw, v["score"], f"Restored from v{n}")
    return get_project(owner, pid)


def set_share(owner: str, pid: str, enabled: bool) -> dict:
    with engine().begin() as conn:
        row = _project_row(conn, owner, pid)
        token = (row.share_token or secrets.token_urlsafe(12)) if enabled else None
        conn.execute(update(projects).where(projects.c.id == pid).values(share_token=token))
    return {"share_token": token}


def get_shared(token: str) -> dict:
    with engine().connect() as conn:
        row = conn.execute(select(projects).where(projects.c.share_token == token)).first()
        if not row or not token:
            raise NotFound("This share link is not active.")
        return {"title": row.title, "updated_at": row.updated_at, "brief": json.loads(row.brief),
                "versions": _version_list(conn, row.id), "_pid": row.id}


def get_shared_version(token: str, n: int) -> dict:
    with engine().connect() as conn:
        row = conn.execute(select(projects.c.id).where(projects.c.share_token == token)).first()
        if not row or not token:
            raise NotFound("This share link is not active.")
        return _version(conn, row.id, n)
