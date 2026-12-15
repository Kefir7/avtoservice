SELECT o.order_date,
       COUNT(DISTINCT o.order_id) AS orders_count,
       COALESCE(SUM(os.quantity * s.price), 0.00) AS revenue
FROM orders AS o
LEFT JOIN order_services AS os ON os.order_id = o.order_id
LEFT JOIN services AS s ON s.service_id = os.service_id
WHERE o.reported_at IS NULL
GROUP BY o.order_date
ORDER BY o.order_date;
