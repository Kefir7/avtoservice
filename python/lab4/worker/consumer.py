"""Чтение очереди заказов с ручным подтверждением сообщений."""

import logging
import time
from contextlib import closing

import pika
import psycopg2
from google.protobuf.message import DecodeError
from pika.adapters.blocking_connection import BlockingChannel
from psycopg2.extensions import TransactionRollbackError, connection

from lab4.common.rabbitmq import ORDERS_QUEUE, declare_order_topology, publish_order_event
from lab4.grpc_api.avtoservice_pb2 import OrderRow
from lab4.registry_client import RegistryClient
from lab4.worker.normalizer import StoreResult, store_order


LOGGER = logging.getLogger(__name__)
RECONNECT_DELAY = 3


def process_order(
    channel: BlockingChannel,
    delivery: pika.spec.Basic.Deliver,
    _properties: pika.BasicProperties,
    body: bytes,
    *,
    db: connection,
    worker_id: str,
) -> None:
    order = OrderRow()
    try:
        order.ParseFromString(body)
        publish_order_event(channel, order, "ORDER_PROCESSING", worker_id)
        result = store_order(db, order)
    except (DecodeError, ValueError, psycopg2.DataError, psycopg2.IntegrityError) as error:
        LOGGER.warning("Заказ %s отклонён: %s", order.order_id, str(error).partition("\n")[0])
        channel.basic_reject(delivery.delivery_tag, requeue=False)
        return

    # Повтор подтверждает уже сохранённый заказ и восстанавливает событие, если
    # предыдущий воркер остановился между коммитом и публикацией.
    if result is not StoreResult.STALE:
        publish_order_event(channel, order, "ORDER_STORED", worker_id)
    channel.basic_ack(delivery.delivery_tag)
    LOGGER.info("Заказ %s, отправка %s: %s", order.order_id, order.send_id, result.value)


def run_worker(
    broker: pika.ConnectionParameters, database: dict[str, str | int], worker_id: str,
    registry: RegistryClient | None = None,
) -> None:
    while True:
        if registry is not None and not registry.config.enabled:
            time.sleep(0.5)
            continue
        try:
            with closing(psycopg2.connect(**database)) as db, pika.BlockingConnection(broker) as rabbit:
                channel = rabbit.channel()
                declare_order_topology(channel)
                channel.confirm_delivery()
                channel.basic_qos(prefetch_count=1)
                LOGGER.info("%s читает очередь %s", worker_id, ORDERS_QUEUE)
                for delivery, properties, body in channel.consume(
                    queue=ORDERS_QUEUE, auto_ack=False, inactivity_timeout=0.5,
                ):
                    if registry is not None and not registry.config.enabled:
                        if delivery is not None:
                            channel.basic_reject(delivery.delivery_tag, requeue=True)
                        break
                    if delivery is not None:
                        process_order(channel, delivery, properties, body, db=db, worker_id=worker_id)
        except (pika.exceptions.AMQPError, psycopg2.OperationalError, psycopg2.InterfaceError, TransactionRollbackError) as error:
            # При закрытии соединения RabbitMQ возвращает неподтверждённый заказ в очередь.
            LOGGER.warning("Сбой обработки: %s. Переподключение через %s с", error, RECONNECT_DELAY)
            time.sleep(RECONNECT_DELAY)
