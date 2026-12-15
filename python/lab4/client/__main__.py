"""Запуск веб-приёмки на компьютере сотрудника."""

import argparse
import logging
import sqlite3
from pathlib import Path

import uvicorn

from lab4.client.catalog import Catalog
from lab4.client.order_identifiers import OrderIdentifiers
from lab4.client.web import create_app
from lab4.common.config import PROJECT
from lab4.registry_client import RegistryClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Веб-приёмка автосервиса ЛР4")
    parser.add_argument("--port", type=int, default=8000, help="Локальный HTTP-порт")
    parser.add_argument("--ingest", default="127.0.0.1:50051", help="Адрес gRPC-сервера ingest")
    parser.add_argument("--branch-id", type=int, default=1, help="Номер филиала")
    parser.add_argument(
        "--catalog", type=Path, default=PROJECT.parent / "3" / "data" / "avtoservice_unf.sqlite",
        help="Файл SQLite с таблицей orders_unf",
    )
    parser.add_argument(
        "--counter-db", type=Path, default=PROJECT / "python" / ".state" / "order-counters.sqlite3",
        help="Файл счётчика заказов и буфера отправок филиала",
    )
    args = parser.parse_args()

    try:
        identifiers = OrderIdentifiers(args.branch_id, args.counter_db)
        catalog = Catalog(args.catalog)
        registry = RegistryClient(f"client-{args.branch_id}", "client", host="127.0.0.1", port=args.port)
        app = create_app(catalog, identifiers, args.ingest, registry)
    except (sqlite3.Error, ValueError) as error:
        parser.error(str(error))

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    with registry:
        uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
