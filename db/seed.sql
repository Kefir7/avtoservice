INSERT INTO clients (client_id, name, phone) VALUES
    (9001, 'Тестовый клиент 1', '+70000009001'),
    (9002, 'Тестовый клиент 2', '+70000009002');

INSERT INTO makes (name) VALUES ('Lada'), ('Toyota');

INSERT INTO models (make_id, name)
SELECT make_id, 'Granta' FROM makes WHERE name = 'Lada'
UNION ALL
SELECT make_id, 'Corolla' FROM makes WHERE name = 'Toyota';

INSERT INTO cars (car_id, model_id, plate, client_id)
SELECT 9001, model_id, 'TEST-9001', 9001 FROM models WHERE name = 'Granta'
UNION ALL
SELECT 9002, model_id, 'TEST-9002', 9002 FROM models WHERE name = 'Corolla';

INSERT INTO mechanics (mechanic_id, name, specialization) VALUES
    (9001, 'Механик Иванов', 'Тормозная система'),
    (9002, 'Механик Петров', 'Обслуживание двигателя');

INSERT INTO services (service_id, name, price) VALUES
    (9001, 'Замена колодок', 2400.00),
    (9002, 'Диагностика', 1100.00),
    (9003, 'Замена масла', 1700.00);

-- branch_id 99 зарезервирован для тестовых заказов.
INSERT INTO orders (order_id, order_date, status, car_id, mechanic_id, reported_at) VALUES
    (99000001, DATE '2026-12-01', 'ожидание', 9001, 9001, NULL),
    (99000002, DATE '2026-12-01', 'в работе', 9002, 9002, NULL),
    (99000003, DATE '2026-12-02', 'выполнен', 9001, 9001, TIMESTAMPTZ '2026-12-02 12:00:00+00');

INSERT INTO order_services (order_id, service_id, quantity) VALUES
    (99000001, 9001, 1),
    (99000001, 9002, 1),
    (99000002, 9003, 1),
    (99000003, 9002, 1);
