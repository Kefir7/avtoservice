"""Запуск gRPC-сервера приёма заказов."""

import argparse
import logging
from concurrent.futures import ThreadPoolExecutor

import grpc

from lab4.common.rabbitmq import connection_parameters
from lab4.grpc_api.avtoservice_pb2_grpc import add_OrderIngestServicer_to_server
from lab4.ingest.server import OrderIngestService
from lab4.registry_client import RegistryClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Приём заказов ЛР4 по gRPC")
    parser.add_argument("--listen", default="127.0.0.1:50051", help="Адрес gRPC-сервера")
    parser.add_argument("--ingest-id", default="ingest-1", help="Идентификатор узла")
    parser.add_argument("--advertise-host", help="Имя или IP ingest для регистрации")
    args = parser.parse_args()

    try:
        broker = connection_parameters()
    except ValueError as error:
        parser.error(str(error))

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("pika").setLevel(logging.WARNING)
    server = grpc.server(ThreadPoolExecutor(max_workers=10))
    port = server.add_insecure_port(args.listen)
    host = args.advertise_host or args.listen.rpartition(":")[0].strip("[]")
    try:
        registry = RegistryClient(args.ingest_id, "ingest", host=host, port=port)
    except ValueError as error:
        parser.error(str(error))
    add_OrderIngestServicer_to_server(OrderIngestService(broker, args.ingest_id, registry), server)
    server.start()
    logging.getLogger(__name__).info("%s слушает %s", args.ingest_id, args.listen)
    with registry:
        try:
            server.wait_for_termination()
        except KeyboardInterrupt:
            server.stop(grace=0).wait()


if __name__ == "__main__":
    main()
