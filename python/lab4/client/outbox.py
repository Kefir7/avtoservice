"""Сохраняет отправки приёмки до подтверждения RabbitMQ."""

import logging
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Literal

import grpc

from lab4.client.ingest_gateway import RPC_TIMEOUT, IngestCallError, IngestGateway
from lab4.grpc_api.avtoservice_pb2 import OrderRow


LOGGER = logging.getLogger(__name__)
RETRY_DELAY = 3
ATTEMPT_LEASE = RPC_TIMEOUT + 5
MAX_PENDING = 100


class OrderPendingError(Exception):
    """У заказа уже есть неподтверждённая отправка."""


class OutboxFullError(Exception):
    """Достигнут лимит неподтверждённых отправок филиала."""


@dataclass(frozen=True)
class Submission:
    order_id: int
    order_version: int
    send_id: str
    status: Literal["PENDING", "ACCEPTED"]
    ingest_id: str | None


@dataclass(frozen=True)
class SubmissionEvent:
    event_id: int
    order_id: int
    order_version: int | None
    send_id: str | None
    kind: Literal["PENDING", "ACCEPTED", "ERROR", "SWITCH"]
    occurred_at: float | None
    detail: str | None


class OrderOutbox:
    def __init__(self, path: Path, branch_id: int, gateway: IngestGateway) -> None:
        self.path = path
        self.branch_id = branch_id
        self.gateway = gateway
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS order_submissions (
                    send_id TEXT PRIMARY KEY,
                    branch_id INTEGER NOT NULL,
                    order_id INTEGER NOT NULL,
                    order_version INTEGER NOT NULL,
                    payload BLOB,
                    retry_at REAL NOT NULL,
                    ingest_id TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS pending_submission_order
                    ON order_submissions (order_id) WHERE payload IS NOT NULL;
                CREATE INDEX IF NOT EXISTS pending_submission_retry
                    ON order_submissions (branch_id, retry_at) WHERE payload IS NOT NULL;
            """)
            self._prepare_journal(db)

    @staticmethod
    def _prepare_journal(db: sqlite3.Connection) -> None:
        db.execute("BEGIN IMMEDIATE")
        columns = db.execute("PRAGMA table_info(submission_events)").fetchall()
        legacy = columns and not any(column[1] == "branch_id" for column in columns)
        if legacy:
            db.execute("ALTER TABLE submission_events RENAME TO submission_events_legacy")
        db.execute("""
            CREATE TABLE IF NOT EXISTS submission_events (
                event_id INTEGER PRIMARY KEY,
                branch_id INTEGER NOT NULL,
                order_id INTEGER NOT NULL,
                order_version INTEGER,
                send_id TEXT REFERENCES order_submissions (send_id),
                kind TEXT NOT NULL CHECK (kind IN ('PENDING', 'ACCEPTED', 'ERROR', 'SWITCH')),
                occurred_at REAL,
                detail TEXT
            )
        """)
        if legacy:
            db.execute("""
                INSERT INTO submission_events (event_id, branch_id, order_id, order_version, send_id, kind, occurred_at, detail)
                SELECT e.event_id, s.branch_id, s.order_id, s.order_version, e.send_id, e.kind, e.occurred_at, e.detail
                FROM submission_events_legacy AS e JOIN order_submissions AS s USING (send_id)
            """)
            db.execute("DROP TABLE submission_events_legacy")
        db.execute("CREATE INDEX IF NOT EXISTS submission_events_by_send ON submission_events (send_id, event_id)")
        db.execute("CREATE INDEX IF NOT EXISTS submission_events_by_branch ON submission_events (branch_id, event_id)")
        db.execute("""
            INSERT INTO submission_events (branch_id, order_id, order_version, send_id, kind, detail)
            SELECT s.branch_id, s.order_id, s.order_version, s.send_id,
                   CASE WHEN s.ingest_id IS NULL THEN 'PENDING' ELSE 'ACCEPTED' END, s.ingest_id
            FROM order_submissions AS s
            WHERE NOT EXISTS (SELECT 1 FROM submission_events AS e WHERE e.send_id = s.send_id)
            ORDER BY s.rowid
        """)

    def submit(self, order: OrderRow) -> Submission:
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("""
                SELECT 1 FROM order_submissions WHERE order_id = ? AND payload IS NOT NULL
            """, (order.order_id,)).fetchone():
                raise OrderPendingError
            (pending_count,) = db.execute("""
                SELECT count(*) FROM order_submissions WHERE branch_id = ? AND payload IS NOT NULL
            """, (self.branch_id,)).fetchone()
            if pending_count >= MAX_PENDING:
                raise OutboxFullError
            db.execute("""
                INSERT INTO order_submissions (send_id, branch_id, order_id, order_version, payload, retry_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (order.send_id, self.branch_id, order.order_id, order.order_version,
                  order.SerializeToString(), time.time() + ATTEMPT_LEASE))
            self._record_event(db, order.order_id, order.order_version, order.send_id, "PENDING")
        # Сначала фиксируем исходный OrderRow, затем пробуем отправить его.
        return self._deliver(order)

    def get(self, send_id: str) -> Submission | None:
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            row = db.execute("""
                SELECT order_id, order_version, ingest_id FROM order_submissions
                WHERE branch_id = ? AND send_id = ?
            """, (self.branch_id, send_id)).fetchone()
        if row is None:
            return None
        order_id, version, ingest_id = row
        return Submission(order_id, version, send_id, "PENDING" if ingest_id is None else "ACCEPTED", ingest_id)

    def events(self, *, after: int | None = None, before: int | None = None) -> list[SubmissionEvent]:
        direction = "ASC" if after is not None else "DESC"
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            rows = db.execute(f"""
                SELECT event_id, order_id, order_version, send_id, kind, occurred_at, detail
                FROM submission_events WHERE branch_id = ? AND event_id > ? AND (? IS NULL OR event_id < ?)
                ORDER BY event_id {direction} LIMIT 50
            """, (self.branch_id, after or 0, before, before)).fetchall()
        return [SubmissionEvent(*row) for row in rows]

    def record_switch(
        self, order_id: int, previous: str, current: str,
        order_version: int | None = None, send_id: str | None = None,
    ) -> None:
        try:
            with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
                self._record_event(db, order_id, order_version, send_id, "SWITCH", f"{previous} → {current}")
        except sqlite3.Error:
            LOGGER.exception("Не удалось записать переключение с %s на %s", previous, current)

    def retry_pending(self, stop: Event) -> None:
        while not stop.is_set():
            try:
                order = self._claim_due()
                if order is not None:
                    self._deliver(order)
                    continue
            except sqlite3.Error:
                LOGGER.exception("Сбой при обработке буфера отправок")
            stop.wait(1)

    def _claim_due(self) -> OrderRow | None:
        now = time.time()
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            row = db.execute("""
                UPDATE order_submissions SET retry_at = ?
                WHERE rowid = (
                    SELECT rowid FROM order_submissions
                    WHERE branch_id = ? AND payload IS NOT NULL AND retry_at <= ?
                    ORDER BY retry_at, rowid LIMIT 1
                )
                RETURNING payload
            """, (now + ATTEMPT_LEASE, self.branch_id, now)).fetchone()
        return OrderRow.FromString(row[0]) if row is not None else None

    def _deliver(self, order: OrderRow) -> Submission:
        try:
            reply = self.gateway.submit_order(order, lambda previous, current: self.record_switch(
                order.order_id, previous, current, order.order_version, order.send_id,
            ))
        except grpc.RpcError as error:
            reason = error.code().name
        except IngestCallError as error:
            reason = str(error)
        else:
            with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
                result = db.execute("""
                    UPDATE order_submissions SET payload = NULL, ingest_id = ?
                    WHERE send_id = ? AND payload IS NOT NULL
                """, (reply.ingest_id, order.send_id))
                if result.rowcount:
                    self._record_event(db, order.order_id, order.order_version, order.send_id, "ACCEPTED", reply.ingest_id)
            return Submission(order.order_id, order.order_version, order.send_id, "ACCEPTED", reply.ingest_id)

        LOGGER.warning("Отправка %s ждёт повтора: %s", order.send_id, reason)
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            result = db.execute("""
                UPDATE order_submissions SET retry_at = ? WHERE send_id = ? AND payload IS NOT NULL
            """, (time.time() + RETRY_DELAY, order.send_id))
            if result.rowcount:
                last_event = db.execute("""
                    SELECT kind, detail FROM submission_events
                    WHERE send_id = ? AND kind != 'SWITCH' ORDER BY event_id DESC LIMIT 1
                """, (order.send_id,)).fetchone()
                if last_event != ("ERROR", reason):
                    self._record_event(db, order.order_id, order.order_version, order.send_id, "ERROR", reason)
        return Submission(order.order_id, order.order_version, order.send_id, "PENDING", None)

    def _record_event(
        self, db: sqlite3.Connection, order_id: int, version: int | None,
        send_id: str | None, kind: str, detail: str | None = None,
    ) -> None:
        db.execute("""
            INSERT INTO submission_events (branch_id, order_id, order_version, send_id, kind, occurred_at, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (self.branch_id, order_id, version, send_id, kind, time.time(), detail))
