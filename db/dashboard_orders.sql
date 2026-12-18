SELECT o.order_id,
       o.order_date,
       concat_ws(' ', mk.name, m.name, c.plate) AS car,
       COALESCE(s.items, '[]'::jsonb) AS services,
       me.name AS mechanic,
       o.status,
       o.reported_at, o.order_version, o.last_send_id::text
FROM orders AS o
JOIN cars AS c USING (car_id)
JOIN models AS m USING (model_id)
JOIN makes AS mk USING (make_id)
JOIN mechanics AS me USING (mechanic_id)
LEFT JOIN LATERAL (
    SELECT jsonb_agg(jsonb_build_object('name', sv.name, 'quantity', os.quantity)
                     ORDER BY sv.name) AS items
    FROM order_services AS os
    JOIN services AS sv USING (service_id)
    WHERE os.order_id = o.order_id
) AS s ON true
ORDER BY o.order_id;
