"""Подключение к RabbitMQ и имена ресурсов ЛР4."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import pika
from pika.adapters.blocking_connection import BlockingChannel

from lab4.common.config import load_settings

if TYPE_CHECKING:
    from lab4.grpc_api.avtoservice_pb2 import OrderRow


ORDERS_QUEUE = "orders"
EVENTS_EXCHANGE = "events"


def connection_parameters() -> pika.ConnectionParameters:
    config = load_settings()
    password = config.get("LAB4_AMQP_APP_PASSWORD")
    if not password:
        raise ValueError("Укажите LAB4_AMQP_APP_PASSWORD в Project/.env или в окружении")
    return pika.ConnectionParameters(
        host=config.get("LAB4_AMQP_HOST") or config.get("LAB4_BIND_IP") or "127.0.0.1",
        port=int(config.get("LAB4_AMQP_PORT") or "15673"),
        virtual_host=config.get("LAB4_AMQP_VHOST") or "lab4",
        credentials=pika.PlainCredentials("lab4_app", password),
        socket_timeout=5,
        stack_timeout=10,
        blocked_connection_timeout=10,
    )


def declare_order_topology(channel: BlockingChannel) -> None:
    channel.queue_declare(queue=ORDERS_QUEUE, durable=True)
    declare_events_exchange(channel)


def declare_events_exchange(channel: BlockingChannel) -> None:
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="fanout", durable=True)


def publish_order_event(channel: BlockingChannel, order: OrderRow, event_type: str, node_id: str) -> None:
    event = {
        "type": event_type,
        "order_id": order.order_id,
        "send_id": order.send_id,
        "stage": event_type.removeprefix("ORDER_").lower(),
        "status": order.status,
        "mechanic": order.mechanic_name,
        "node_id": node_id,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    channel.basic_publish(
        exchange=EVENTS_EXCHANGE,
        routing_key="",
        body=json.dumps(event, ensure_ascii=False).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json"),
    )
