-- Схема ЛР3 для новой базы ЛР4. Источник: Lab/3/vps/sql/schema.sql.
CREATE TABLE clients (
    client_id INTEGER PRIMARY KEY,
    name      VARCHAR(100) NOT NULL,
    phone     VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE makes (
    make_id SERIAL PRIMARY KEY,
    name    VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE models (
    model_id SERIAL PRIMARY KEY,
    make_id  INTEGER NOT NULL REFERENCES makes(make_id),
    name     VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE cars (
    car_id    INTEGER PRIMARY KEY,
    model_id  INTEGER NOT NULL REFERENCES models(model_id),
    plate     VARCHAR(20) NOT NULL UNIQUE,
    client_id INTEGER NOT NULL REFERENCES clients(client_id)
);

CREATE TABLE mechanics (
    mechanic_id    INTEGER PRIMARY KEY,
    name           VARCHAR(100) NOT NULL,
    specialization VARCHAR(100) NOT NULL
);

CREATE TABLE services (
    service_id INTEGER PRIMARY KEY,
    name       VARCHAR(150) NOT NULL UNIQUE,
    price      NUMERIC(10,2) NOT NULL CHECK (price >= 0)
);

CREATE TABLE orders (
    order_id    INTEGER PRIMARY KEY,
    order_date  DATE NOT NULL,
    status      VARCHAR(20) NOT NULL CHECK (status IN ('выполнен', 'в работе', 'ожидание')),
    car_id      INTEGER NOT NULL REFERENCES cars(car_id),
    mechanic_id INTEGER NOT NULL REFERENCES mechanics(mechanic_id),
    reported_at TIMESTAMPTZ,
    order_version INTEGER NOT NULL DEFAULT 0 CHECK (order_version >= 0),
    last_send_id UUID
);

CREATE TABLE order_services (
    order_id   INTEGER NOT NULL REFERENCES orders(order_id),
    service_id INTEGER NOT NULL REFERENCES services(service_id),
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, service_id)
);
