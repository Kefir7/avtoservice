"""Собирает пакеты из PostgreSQL и передаёт их в FIFO."""

import argparse
import logging
import sys
from contextlib import closing
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import psycopg2

from lab4.common.config import PROJECT
from lab4.common.postgres import connection_options
from lab4.registry_client import RegistryClient
from lab4.reports.fifo import DEFAULT_FIFO, send_packet


REVENUE_SQL = PROJECT / "db" / "report_pending_revenue.sql"


def build_packet(db) -> dict | None:
    db.set_session(isolation_level="REPEATABLE READ", readonly=True)
    with db, db.cursor() as cursor:
        cursor.execute("""
            SELECT order_id, order_version
            FROM orders
            WHERE reported_at IS NULL
            ORDER BY order_id
        """)
        orders = [
            {"order_id": order_id, "order_version": version}
            for order_id, version in cursor.fetchall()
        ]
        if not orders:
            return None

        cursor.execute(REVENUE_SQL.read_text(encoding="utf-8"))
        rows = [
            {"date": day.isoformat(), "orders_count": count, "revenue": str(revenue)}
            for day, count, revenue in cursor.fetchall()
        ]

    return {"report_id": str(uuid4()), "orders": orders, "rows": rows}


def send_report(fifo: Path, *, periodic: bool = False) -> int:
    try:
        with closing(psycopg2.connect(**connection_options())) as db:
            packet = build_packet(db)
        if packet is None:
            if not periodic:
                print("Нет заказов для отчёта.")
            return 0
        if not send_packet(fifo, packet):
            print(f"Запустите xlsx_writer для FIFO {fifo}", file=sys.stderr)
            return 1
    except (OSError, ValueError, RuntimeError, psycopg2.Error) as exc:
        print(f"Ошибка формирования отчёта: {exc}", file=sys.stderr)
        return 1

    print(f"Пакет {packet['report_id']} передан. Заказов: {len(packet['orders'])}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Передавать пакеты отчётов через FIFO")
    parser.add_argument("--fifo", type=Path, default=DEFAULT_FIFO)
    parser.add_argument("--loop", action="store_true", help="Проверять заказы по report_interval из реестра")
    args = parser.parse_args()

    if not args.loop:
        return send_report(args.fifo)

    logging.basicConfig(level=logging.INFO)
    with RegistryClient("report-service-1", "report_service") as registry:
        last_run = None
        while True:
            config = registry.config
            if registry.configured and config.version == 0:
                sleep(0.2)
                continue
            wait = 0 if last_run is None else last_run + config.report_interval - monotonic()
            if wait > 0:
                sleep(min(wait, 0.2))
                continue
            send_report(args.fifo, periodic=True)
            last_run = monotonic()


if __name__ == "__main__":
    raise SystemExit(main())
