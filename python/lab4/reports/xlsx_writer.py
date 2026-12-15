"""Сохраняет Excel, отмечает версии заказов и публикует REPORT_BUILT."""

import argparse
import logging
import sys
from contextlib import closing
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from uuid import UUID

import pika
import psycopg2
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side

from lab4.common.config import PROJECT
from lab4.common.postgres import connection_options
from lab4.registry_client import RegistryClient
from lab4.reports.events import publish_pending, record_built
from lab4.reports.fifo import DEFAULT_FIFO, read_packet


def save_report(packet: dict, output_dir: Path) -> Path:
    report_id = UUID(packet["report_id"])
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Выручка по дням"
    sheet.append(["Дата", "Количество заказов", "Выручка, руб."])
    sheet.freeze_panes = "A2"

    thin = Side(style="thin")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    centered = Alignment(horizontal="center")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = centered
        cell.border = border

    for row in packet["rows"]:
        amount = Decimal(row["revenue"])
        sheet.append([date.fromisoformat(row["date"]), row["orders_count"], amount])
        day_cell, count_cell, amount_cell = sheet[sheet.max_row]
        day_cell.number_format = "dd.mm.yyyy"
        count_cell.alignment = centered
        amount_cell.number_format = "#,##0.00"
        for cell in (day_cell, count_cell, amount_cell):
            cell.border = border

    sheet.column_dimensions["A"].width = 14
    sheet.column_dimensions["B"].width = 24
    sheet.column_dimensions["C"].width = 18

    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / f"report-{report_id}.xlsx"
    with NamedTemporaryFile(dir=output_dir, suffix=".xlsx", delete=False) as stream:
        draft = Path(stream.name)
    try:
        workbook.save(draft)
        draft.replace(destination)
    finally:
        draft.unlink(missing_ok=True)
        workbook.close()
    return destination


def send_saved_events(*, quiet_if_empty: bool = False) -> int:
    try:
        with closing(psycopg2.connect(**connection_options())) as db:
            published = publish_pending(db)
    except (OSError, ValueError, psycopg2.Error, pika.exceptions.AMQPError) as exc:
        print(f"Подтверждение REPORT_BUILT не получено: {exc}", file=sys.stderr)
        return 1
    if published or not quiet_if_empty:
        print(f"Событий REPORT_BUILT подтверждено: {published}")
    return 0


def receive_report(fifo: Path, output_dir: Path, *, timeout: float | None = None) -> int:
    try:
        packet = read_packet(fifo, timeout=timeout)
        if packet is None:
            return 0
        orders = [(order["order_id"], order["order_version"]) for order in packet["orders"]]
        output_path = save_report(packet, output_dir)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, InvalidOperation) as exc:
        print(f"Ошибка записи Excel: {exc}", file=sys.stderr)
        return 1

    print(f"Отчёт сохранён: {output_path}")
    try:
        with closing(psycopg2.connect(**connection_options())) as db:
            marked = record_built(db, packet, orders)
    except (ValueError, InvalidOperation, psycopg2.Error) as exc:
        print(f"Ошибка обновления reported_at: {exc}", file=sys.stderr)
        return 1

    print(f"Заказов отмечено: {marked} из {len(orders)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Читать отчёты из FIFO и сохранять Excel")
    parser.add_argument("--fifo", type=Path, default=DEFAULT_FIFO)
    parser.add_argument("--output-dir", type=Path, default=PROJECT / "output" / "reports")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish-pending", action="store_true", help="Отправить сохранённые события из PostgreSQL")
    mode.add_argument("--loop", action="store_true", help="Ожидать следующие отчёты после записи файла")
    args = parser.parse_args()

    if args.publish_pending:
        return send_saved_events()
    if not args.loop:
        return receive_report(args.fifo, args.output_dir) or send_saved_events()

    logging.basicConfig(level=logging.INFO)
    with RegistryClient("xlsx-writer-1", "xlsx_writer"):
        while True:
            if receive_report(args.fifo, args.output_dir, timeout=5):
                sleep(1)
            send_saved_events(quiet_if_empty=True)


if __name__ == "__main__":
    raise SystemExit(main())
