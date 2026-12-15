"""Хранит REPORT_BUILT вместе с отметками заказов и публикует в RabbitMQ."""

from contextlib import ExitStack
from datetime import datetime, timezone
from decimal import Decimal

import pika
from psycopg2.extensions import connection
from psycopg2.extras import Json, execute_values

from lab4.common.rabbitmq import EVENTS_EXCHANGE, connection_parameters, declare_events_exchange


def record_built(db: connection, packet: dict, orders: list[tuple[int, int]]) -> int:
    revenue = sum((Decimal(row["revenue"]) for row in packet["rows"]), Decimal("0.00"))
    with db, db.cursor() as cursor:
        marked = execute_values(cursor, """
            UPDATE orders AS o
            SET reported_at = CURRENT_TIMESTAMP
            FROM (VALUES %s) AS saved(order_id, order_version)
            WHERE o.order_id = saved.order_id
              AND o.order_version = saved.order_version
              AND o.reported_at IS NULL
            RETURNING o.order_id
        """, orders, fetch=True)
        event = {
            "type": "REPORT_BUILT",
            "report_id": packet["report_id"],
            "order_ids": [order_id for order_id, _ in orders],
            "orders": packet["orders"],
            "orders_count": len(orders),
            "marked_order_ids": sorted(order_id for (order_id,) in marked),
            "node_id": "xlsx-writer-1",
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        }
        cursor.execute("""
            INSERT INTO report_event_outbox (report_id, payload)
            VALUES (%s, %s::jsonb || jsonb_build_object('revenue', %s::numeric))
            ON CONFLICT (report_id) DO NOTHING
        """, (packet["report_id"], Json(event), revenue))
    return len(marked)


def publish_pending(db: connection) -> int:
    published = 0
    with ExitStack() as resources:
        channel = None
        while True:
            with db, db.cursor() as cursor:
                cursor.execute("""
                    SELECT report_id::text, payload::text
                    FROM report_event_outbox
                    WHERE published_at IS NULL
                    ORDER BY report_id
                    LIMIT 1 FOR UPDATE SKIP LOCKED
                """)
                event = cursor.fetchone()
                if event is None:
                    return published
                report_id, payload = event
                if channel is None:
                    broker = resources.enter_context(pika.BlockingConnection(connection_parameters()))
                    channel = broker.channel()
                    declare_events_exchange(channel)
                    channel.confirm_delivery()

                channel.basic_publish(
                    exchange=EVENTS_EXCHANGE,
                    routing_key="",
                    body=payload.encode("utf-8"),
                    properties=pika.BasicProperties(
                        content_type="application/json", delivery_mode=2, message_id=report_id,
                    ),
                    mandatory=True,
                )
                cursor.execute("""
                    UPDATE report_event_outbox SET published_at = clock_timestamp()
                    WHERE report_id = %s
                """, (report_id,))
            published += 1
