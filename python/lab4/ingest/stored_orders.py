"""Чтение сохранённой версии заказа для GetOrder."""

from contextlib import closing

import psycopg2
from psycopg2.extras import RealDictCursor

from lab4.common.postgres import connection_options
from lab4.grpc_api.avtoservice_pb2 import OrderRow


def load_order(order_id: int) -> OrderRow | None:
    with closing(psycopg2.connect(**connection_options())) as db:
        db.set_session(readonly=True)
        with db.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("""
                SELECT o.order_id, o.order_date::text AS order_date, o.status, o.order_version,
                       COALESCE(o.last_send_id::text, '') AS send_id,
                       c.car_id, mk.name AS make, m.name AS model, c.plate,
                       cl.client_id, cl.name AS client_name, cl.phone AS client_phone,
                       me.mechanic_id, me.name AS mechanic_name, me.specialization,
                       COALESCE(s.items, '[]'::jsonb) AS services
                FROM orders AS o
                JOIN cars AS c USING (car_id)
                JOIN clients AS cl USING (client_id)
                JOIN models AS m USING (model_id)
                JOIN makes AS mk USING (make_id)
                JOIN mechanics AS me USING (mechanic_id)
                LEFT JOIN LATERAL (
                    SELECT jsonb_agg(jsonb_build_object(
                        'service_id', sv.service_id, 'name', sv.name,
                        'price', sv.price::text, 'quantity', os.quantity
                    ) ORDER BY sv.service_id) AS items
                    FROM order_services AS os
                    JOIN services AS sv USING (service_id)
                    WHERE os.order_id = o.order_id
                ) AS s ON true
                WHERE o.order_id = %s
            """, (order_id,))
            row = cursor.fetchone()
    return OrderRow(**row) if row is not None else None
