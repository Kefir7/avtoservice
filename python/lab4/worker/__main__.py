"""Запуск воркера очереди заказов."""

import argparse
import logging

from lab4.common.postgres import connection_options
from lab4.common.rabbitmq import connection_parameters
from lab4.registry_client import RegistryClient
from lab4.worker.consumer import run_worker


def main() -> None:
    parser = argparse.ArgumentParser(description="Сохранение заказов ЛР4 из RabbitMQ в PostgreSQL")
    parser.add_argument("--worker-id", default="worker-1", help="Идентификатор воркера в событиях")
    args = parser.parse_args()

    try:
        broker = connection_parameters()
        database = connection_options()
        registry = RegistryClient(args.worker_id, "worker")
    except ValueError as error:
        parser.error(str(error))

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("pika").setLevel(logging.WARNING)
    with registry:
        try:
            run_worker(broker, database, args.worker_id, registry)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
