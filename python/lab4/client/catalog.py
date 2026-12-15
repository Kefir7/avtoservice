"""Справочники приёмки из локальной базы ЛР3."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Iterable

from lab4.grpc_api.avtoservice_pb2 import OrderRow, ServiceItem


class Catalog:
    def __init__(self, path: Path) -> None:
        self.cars: dict[int, sqlite3.Row] = {}
        self.mechanics: dict[int, sqlite3.Row] = {}
        self.services: dict[int, ServiceItem] = {}

        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("""
                SELECT car_id, make, model, plate, client_id, client_name, client_phone,
                       mechanic_id, mechanic_name, specialization, services
                FROM orders_unf ORDER BY order_id
            """)
            for row in rows:
                self.cars[row["car_id"]] = row
                self.mechanics[row["mechanic_id"]] = row
                for chunk in row["services"].split(";"):
                    if chunk.strip():
                        service_id, name, price, _ = chunk.strip().split(":")
                        item = ServiceItem(service_id=int(service_id), name=name, price=price)
                        self.services[item.service_id] = item

    def options(self) -> dict[str, list[dict]]:
        return {
            "cars": [
                {"id": car_id, "label": f"{row['make']} {row['model']} · {row['plate']} · {row['client_name']}"}
                for car_id, row in self.cars.items()
            ],
            "mechanics": [
                {"id": mechanic_id, "label": row["mechanic_name"]}
                for mechanic_id, row in self.mechanics.items()
            ],
            "services": [
                {"id": item.service_id, "label": f"{item.name} · {item.price} ₽"}
                for item in self.services.values()
            ],
        }

    def draft(self, car_id: int, mechanic_id: int, quantities: dict[int, int]) -> OrderRow:
        car = self.cars[car_id]
        order = OrderRow(
            car_id=car_id, make=car["make"], model=car["model"], plate=car["plate"],
            client_id=car["client_id"], client_name=car["client_name"], client_phone=car["client_phone"],
            services=self.select_services(quantities),
        )
        self.assign_mechanic(order, mechanic_id)
        return order

    def assign_mechanic(self, order: OrderRow, mechanic_id: int) -> None:
        mechanic = self.mechanics[mechanic_id]
        order.mechanic_id = mechanic_id
        order.mechanic_name = mechanic["mechanic_name"]
        order.specialization = mechanic["specialization"]

    def select_services(
        self, quantities: dict[int, int], current: Iterable[ServiceItem] = ()
    ) -> list[ServiceItem]:
        available = {**self.services, **{service.service_id: service for service in current}}
        selected = []
        for service_id, quantity in quantities.items():
            service = available[service_id]
            selected.append(ServiceItem(service_id=service_id, name=service.name, price=service.price, quantity=quantity))
        return selected
