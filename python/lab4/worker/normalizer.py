"""Сохранение полного снимка заказа в нормализованной базе PostgreSQL."""

from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from uuid import UUID

from psycopg2.extensions import connection

from lab4.grpc_api.avtoservice_pb2 import OrderRow


STATUS_RANK = {"ожидание": 0, "в работе": 1, "выполнен": 2}
ORDER_LOCK_NAMESPACE = 4


class StoreResult(Enum):
    STORED = "stored"
    DUPLICATE = "duplicate"
    STALE = "stale"


def store_order(db: connection, order: OrderRow) -> StoreResult:
    """Сохраняет заказ в одной транзакции на отдельном соединении воркера."""
    if order.order_id <= 0 or order.order_version <= 0:
        raise ValueError("order_id и order_version должны быть положительными")
    send_id = str(UUID(order.send_id))

    with db, db.cursor() as cursor:
        # Блокировка действует и когда строки заказа ещё нет.
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", (ORDER_LOCK_NAMESPACE, order.order_id))
        cursor.execute("""
            SELECT order_version, last_send_id::text, status
            FROM orders WHERE order_id = %s FOR UPDATE
        """, (order.order_id,))
        current = cursor.fetchone()
        if current is not None:
            version, previous_send_id, previous_status = current
            if send_id == previous_send_id:
                return StoreResult.DUPLICATE
            if order.order_version < version:
                return StoreResult.STALE
            if order.order_version == version:
                raise ValueError("Эта версия уже занята другой отправкой")
            if order.status in STATUS_RANK and STATUS_RANK[order.status] < STATUS_RANK[previous_status]:
                raise ValueError("Статус заказа нельзя перевести назад")

        if order.status not in STATUS_RANK:
            raise ValueError(f"Неизвестный статус заказа: {order.status!r}")
        order_date = date.fromisoformat(order.order_date)
        _store_catalog_entries(cursor, order)

        cursor.execute("""
            INSERT INTO orders (order_id, order_date, status, car_id, mechanic_id,
                                order_version, last_send_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (order_id) DO UPDATE SET
                order_date = EXCLUDED.order_date,
                status = EXCLUDED.status,
                car_id = EXCLUDED.car_id,
                mechanic_id = EXCLUDED.mechanic_id,
                order_version = EXCLUDED.order_version,
                last_send_id = EXCLUDED.last_send_id,
                reported_at = NULL
        """, (order.order_id, order_date, order.status, order.car_id, order.mechanic_id,
              order.order_version, send_id))
        cursor.execute("DELETE FROM order_services WHERE order_id = %s", (order.order_id,))
        cursor.executemany("""
            INSERT INTO order_services (order_id, service_id, quantity) VALUES (%s, %s, %s)
        """, [(order.order_id, item.service_id, item.quantity) for item in order.services])

    return StoreResult.STORED


def _store_catalog_entries(cursor, order: OrderRow) -> None:
    cursor.execute("""
        INSERT INTO makes (name) VALUES (%s)
        ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
        RETURNING make_id
    """, (order.make,))
    make_id = cursor.fetchone()[0]

    cursor.execute("""
        INSERT INTO models (make_id, name) VALUES (%s, %s)
        ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
        RETURNING model_id
    """, (make_id, order.model))
    model_id = cursor.fetchone()[0]

    cursor.execute("""
        INSERT INTO clients (client_id, name, phone) VALUES (%s, %s, %s)
        ON CONFLICT (client_id) DO NOTHING
    """, (order.client_id, order.client_name, order.client_phone))
    cursor.execute("""
        INSERT INTO mechanics (mechanic_id, name, specialization) VALUES (%s, %s, %s)
        ON CONFLICT (mechanic_id) DO NOTHING
    """, (order.mechanic_id, order.mechanic_name, order.specialization))
    cursor.execute("""
        INSERT INTO cars (car_id, model_id, plate, client_id) VALUES (%s, %s, %s, %s)
        ON CONFLICT (car_id) DO NOTHING
    """, (order.car_id, model_id, order.plate, order.client_id))

    services = []
    for item in sorted(order.services, key=lambda item: item.service_id):
        try:
            price = Decimal(item.price)
        except InvalidOperation as error:
            raise ValueError(f"Некорректная цена услуги {item.service_id}") from error
        if not price.is_finite() or price < 0:
            raise ValueError(f"Некорректная цена услуги {item.service_id}")
        services.append((item.service_id, item.name, price))
    cursor.executemany("""
        INSERT INTO services (service_id, name, price) VALUES (%s, %s, %s)
        ON CONFLICT (service_id) DO NOTHING
    """, services)
