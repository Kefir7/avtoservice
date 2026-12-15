import argparse
import json
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pika
import psycopg2
from dotenv import dotenv_values


PROJECT = Path(__file__).resolve().parents[1]


def check_postgres(config, host):
    with closing(psycopg2.connect(
        host=host,
        port=int(config["LAB4_PG_PORT"]),
        dbname="avtoservice_lab4",
        user="lab4_dashboard",
        password=config["LAB4_PG_DASHBOARD_PASSWORD"],
        connect_timeout=5,
    )) as connection, connection.cursor() as cursor:
        cursor.execute((PROJECT / "db" / "dashboard_orders.sql").read_text(encoding="utf-8"))
        orders = {row[0]: row for row in cursor.fetchall()}
        if len(orders[99000001][3]) != 2:
            raise RuntimeError("Ожидались две услуги в одном заказе")
        cursor.execute("""
            SELECT has_table_privilege(current_user, 'public.orders', 'UPDATE'),
                   has_table_privilege('lab4_app', 'public.orders', 'UPDATE')
        """)
        if cursor.fetchone() != (False, True):
            raise RuntimeError("Проверь права записи панели и воркера")
    print("PostgreSQL: тестовый заказ доступен, права панели и воркера проверены")


def connect_broker(config, host, user, password_key):
    return pika.BlockingConnection(pika.ConnectionParameters(
        host=host,
        port=int(config["LAB4_AMQP_PORT"]),
        virtual_host="lab4",
        credentials=pika.PlainCredentials(user, config[password_key]),
        socket_timeout=5,
        stack_timeout=10,
        blocked_connection_timeout=10,
    ))


def check_rabbitmq(config, host):
    with connect_broker(config, host, "lab4_app", "LAB4_AMQP_APP_PASSWORD") as app:
        publisher = app.channel()
        publisher.queue_declare(queue="orders", durable=True)
        publisher.exchange_declare(exchange="events", exchange_type="fanout", durable=True)
        publisher.confirm_delivery()

        with connect_broker(config, host, "lab4_dashboard", "LAB4_AMQP_DASHBOARD_PASSWORD") as panel:
            subscriber = panel.channel()
            check_id = uuid4().hex
            queue = f"dashboard.{check_id}"
            subscriber.queue_declare(queue=queue, exclusive=True)
            subscriber.queue_bind(queue=queue, exchange="events")
            payload = json.dumps({"type": "ENVIRONMENT_CHECK", "check_id": check_id}).encode()
            publisher.basic_publish(
                exchange="events", routing_key="", body=payload,
                properties=pika.BasicProperties(content_type="application/json"), mandatory=True,
            )
            for _, _, body in subscriber.consume(queue, auto_ack=True, inactivity_timeout=5):
                if body == payload:
                    break
                if body is None:
                    raise RuntimeError("Панель не получила контрольное событие")
    print("RabbitMQ: очередь заказов, обменник и доставка в отдельную очередь панели проверены")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Проверить отдельную среду ЛР4")
    parser.add_argument("--host", help="Адрес для подключения, если он отличается от LAB4_BIND_IP")
    args = parser.parse_args()
    config = dotenv_values(PROJECT / ".env", interpolate=False)
    host = args.host or config.get("LAB4_BIND_IP", "127.0.0.1")
    check_postgres(config, host)
    check_rabbitmq(config, host)
