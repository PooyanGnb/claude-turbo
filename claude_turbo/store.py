"""SQLite queue. One connection, guarded by a lock, shared by the API and the worker."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4


CHAT_NEW = "new"
CHAT_CONTINUE = "continue"
CHATS = {CHAT_NEW, CHAT_CONTINUE}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class IdempotencyConflict(Exception):
    """The same Idempotency-Key was reused with a different body."""


@dataclass
class Job:
    id: str
    status: str
    prompt: str
    return_url: str
    metadata: dict
    chat: str
    result: str | None
    error: str | None
    idempotency_key: str | None
    webhook_attempts: int
    webhook_error: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    client_ip: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "chat": self.chat,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


class Store:
    def __init__(self, path: str) -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._migrate()
        self.interrupted = self.fail_interrupted()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_job(
        self,
        *,
        prompt: str,
        return_url: str,
        metadata: dict,
        idempotency_key: str | None,
        chat: str = CHAT_NEW,
        client_ip: str = "",
    ) -> Job:
        if chat not in CHATS:
            raise ValueError(f"chat must be {CHAT_NEW!r} or {CHAT_CONTINUE!r}")
        with self._lock:
            if idempotency_key:
                existing = self._find_key(idempotency_key)
                if existing is not None:
                    self._require_same(existing, prompt, return_url, metadata, chat)
                    return existing
            job = Job(
                id="job_" + uuid4().hex,
                status="queued",
                prompt=prompt,
                return_url=return_url,
                metadata=metadata,
                chat=chat,
                result=None,
                error=None,
                idempotency_key=idempotency_key,
                webhook_attempts=0,
                webhook_error=None,
                created_at=utcnow(),
                started_at=None,
                finished_at=None,
                client_ip=client_ip,
            )
            try:
                self._insert(job)
            except sqlite3.IntegrityError:
                existing = self._find_key(idempotency_key or "")
                if existing is None:
                    raise
                self._require_same(existing, prompt, return_url, metadata, chat)
                return existing
            return job

    def find_idempotency(self, key: str) -> Job | None:
        with self._lock:
            return self._find_key(key)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._get(job_id)

    def claim_next(self) -> Job | None:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    """
                    SELECT id FROM jobs
                    WHERE status = 'queued'
                    ORDER BY created_at, id
                    LIMIT 1
                    """
                ).fetchone()
                if row is None:
                    self._conn.execute("COMMIT")
                    return None
                now = utcnow()
                updated = self._conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'running', started_at = ?
                    WHERE id = ? AND status = 'queued'
                    """,
                    (now, row["id"]),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            if updated.rowcount != 1:
                return None
            return self._get(row["id"])

    def finish(
        self,
        job_id: str,
        *,
        status: str,
        result: str | None = None,
        error: str | None = None,
    ) -> None:
        if status not in {"succeeded", "failed"}:
            raise ValueError(f"cannot finish a job as {status}")
        with self._lock:
            self._conn.execute(
                """
                UPDATE jobs
                SET status = ?, result = ?, error = ?, finished_at = ?
                WHERE id = ?
                """,
                (status, result, error, utcnow(), job_id),
            )

    def record_webhook(self, job_id: str, attempts: int, error: str | None) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE jobs SET webhook_attempts = ?, webhook_error = ? WHERE id = ?",
                (attempts, error, job_id),
            )

    def fail_interrupted(self) -> list[Job]:
        """Mark jobs left running by a previous process as failed."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id FROM jobs WHERE status = 'running'"
            ).fetchall()
            if not rows:
                return []
            self._conn.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    error = 'worker restarted while job was running',
                    finished_at = ?
                WHERE status = 'running'
                """,
                (utcnow(),),
            )
            jobs = []
            for row in rows:
                job = self._get(row["id"])
                if job is not None:
                    jobs.append(job)
            return jobs

    def _migrate(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                prompt TEXT NOT NULL,
                return_url TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                result TEXT,
                error TEXT,
                idempotency_key TEXT UNIQUE,
                webhook_attempts INTEGER NOT NULL DEFAULT 0,
                webhook_error TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT,
                chat TEXT NOT NULL DEFAULT 'new',
                client_ip TEXT NOT NULL DEFAULT ''
            )
            """
        )
        columns = {row["name"] for row in self._conn.execute("PRAGMA table_info(jobs)")}
        if "chat" not in columns:
            self._conn.execute("ALTER TABLE jobs ADD COLUMN chat TEXT NOT NULL DEFAULT 'new'")
        if "client_ip" not in columns:
            self._conn.execute("ALTER TABLE jobs ADD COLUMN client_ip TEXT NOT NULL DEFAULT ''")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_jobs_queue ON jobs (status, created_at)"
        )

    def _insert(self, job: Job) -> None:
        self._conn.execute(
            """
            INSERT INTO jobs (
                id, status, prompt, return_url, metadata_json, result, error,
                idempotency_key, webhook_attempts, webhook_error,
                created_at, started_at, finished_at, chat, client_ip
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job.id,
                job.status,
                job.prompt,
                job.return_url,
                json.dumps(job.metadata, ensure_ascii=False, sort_keys=True),
                job.result,
                job.error,
                job.idempotency_key,
                job.webhook_attempts,
                job.webhook_error,
                job.created_at,
                job.started_at,
                job.finished_at,
                job.chat,
                job.client_ip,
            ),
        )

    def _get(self, job_id: str) -> Job | None:
        row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return self._row(row)

    def _find_key(self, key: str) -> Job | None:
        row = self._conn.execute(
            "SELECT * FROM jobs WHERE idempotency_key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        return self._row(row)

    def _require_same(
        self,
        existing: Job,
        prompt: str,
        return_url: str,
        metadata: dict,
        chat: str,
    ) -> None:
        if (
            existing.prompt != prompt
            or existing.return_url != return_url
            or existing.metadata != metadata
            or existing.chat != chat
        ):
            raise IdempotencyConflict()

    def _row(self, row: sqlite3.Row) -> Job:
        return Job(
            id=row["id"],
            status=row["status"],
            prompt=row["prompt"],
            return_url=row["return_url"],
            metadata=json.loads(row["metadata_json"]),
            result=row["result"],
            error=row["error"],
            idempotency_key=row["idempotency_key"],
            webhook_attempts=row["webhook_attempts"],
            webhook_error=row["webhook_error"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            chat=row["chat"],
            client_ip=row["client_ip"] if "client_ip" in row.keys() else "",
        )
