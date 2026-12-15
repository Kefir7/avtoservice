"""gRPC-методы для приёма и чтения заказов."""

import logging
from collections.abc import Iterable, Iterator
from itertools import chain

import grpc
import pika
import psycopg2
from pika.adapters.blocking_connection import BlockingChannel

from lab4.common.rabbitmq import ORDERS_QUEUE, declare_order_topology, publish_order_event
from lab4.grpc_api.avtoservice_pb2 import GetOrderRequest, OrderRow, RowAck
from lab4.grpc_api.avtoservice_pb2_grpc import OrderIngestServicer
from lab4.ingest.stored_orders import load_order
from lab4.registry_client import RegistryClient


LOGGER = logging.getLogger(__name__)


class OrderIngestService(OrderIngestServicer):
    def __init__(self, broker: pika.ConnectionParameters, ingest_id: str, registry: RegistryClient | None = None) -> None:
        self.broker = broker
        self.ingest_id = ingest_id
        self.registry = registry

    def _require_enabled(self, context: grpc.ServicerContext) -> None:
        if self.registry is not None and not self.registry.config.enabled:
            context.abort(grpc.StatusCode.UNAVAILABLE, "Ingest выключен через реестр")

    def GetOrder(self, request: GetOrderRequest, context: grpc.ServicerContext) -> OrderRow:
        self._require_enabled(context)
        if request.order_id <= 0:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Номер заказа должен быть положительным")
        try:
            order = load_order(request.order_id)
        except (psycopg2.Error, ValueError):
            LOGGER.exception("Не удалось прочитать заказ %s из PostgreSQL", request.order_id)
            context.abort(grpc.StatusCode.UNAVAILABLE, "Не удалось прочитать заказ из PostgreSQL")
        if order is None:
            context.abort(grpc.StatusCode.NOT_FOUND, f"Заказ №{request.order_id} не найден")
        return order

    def SubmitOrders(
        self, request_iterator: Iterable[OrderRow], context: grpc.ServicerContext
    ) -> Iterator[RowAck]:
        self._require_enabled(context)
        orders = iter(request_iterator)
        first_order = next(orders, None)
        if first_order is None:
            return

        try:
            with pika.BlockingConnection(self.broker) as connection:
                channel = connection.channel()
                declare_order_topology(channel)
                channel.confirm_delivery()

                for order in chain((first_order,), orders):
                    self._require_enabled(context)
                    # mandatory защищает от подтверждения публикации без маршрута в orders.
                    channel.basic_publish(
                        exchange="",
                        routing_key=ORDERS_QUEUE,
                        body=order.SerializeToString(),
                        properties=pika.BasicProperties(
                            content_type="application/protobuf",
                            delivery_mode=pika.DeliveryMode.Persistent,
                            message_id=order.send_id,
                        ),
                        mandatory=True,
                    )
                    self._publish_created(channel, order)
                    yield RowAck(
                        order_id=order.order_id,
                        send_id=order.send_id,
                        status=RowAck.ACCEPTED,
                        ingest_id=self.ingest_id,
                    )
        except pika.exceptions.AMQPError:
            LOGGER.exception("Ошибка RabbitMQ в потоке SubmitOrders")
            context.abort(grpc.StatusCode.UNAVAILABLE, "Ошибка публикации в RabbitMQ")

    def _publish_created(self, channel: BlockingChannel, order: OrderRow) -> None:
        try:
            publish_order_event(channel, order, "ORDER_CREATED", self.ingest_id)
        except pika.exceptions.AMQPError:
            # Заказ уже подтверждён брокером. Клиент всё равно получает RowAck.
            LOGGER.exception("Не удалось опубликовать ORDER_CREATED для заказа %s", order.order_id)
