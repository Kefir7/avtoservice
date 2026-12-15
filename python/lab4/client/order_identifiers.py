"""Идентификаторы заказов и отправок со стороны приёмки."""

import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from lab4.grpc_api.avtoservice_pb2 import OrderRow


BRANCH_RANGE = 1_000_000
MAX_COUNTER = BRANCH_RANGE - 1
MAX_BRANCH_ID = (2**31 - 1 - MAX_COUNTER) // BRANCH_RANGE
TEST_BRANCH_ID = 99


class OrderIdentifiers:
    """Выдаёт номера филиала, сохраняя счётчик между запусками клиента."""

    def __init__(self, branch_id: int, counter_path: Path):
        if type(branch_id) is not int or not 1 <= branch_id <= MAX_BRANCH_ID:
            raise ValueError(f"branch_id должен быть целым числом от 1 до {MAX_BRANCH_ID}")
        if branch_id == TEST_BRANCH_ID:
            raise ValueError(f"branch_id {TEST_BRANCH_ID} зарезервирован для тестовых заказов")
        self.branch_id = branch_id
        self.counter_path = Path(counter_path).resolve()

    def prepare_new_order(self, draft: OrderRow) -> OrderRow:
        """Присваивает черновику номер и UUID его первой отправки."""
        if draft.order_id or draft.send_id:
            raise ValueError("Ожидается черновик без order_id и send_id")

        order = OrderRow()
        order.CopyFrom(draft)
        order.order_id = self._next_order_id()
        order.send_id = str(uuid4())
        order.order_version = 1
        return order

    @staticmethod
    def prepare_edit(draft: OrderRow) -> OrderRow:
        """Сохраняет номер заказа и присваивает правке новый UUID отправки."""
        if draft.order_id <= 0:
            raise ValueError("Для правки нужен положительный order_id")

        order = OrderRow()
        order.CopyFrom(draft)
        order.send_id = str(uuid4())
        order.order_version = draft.order_version + 1
        return order

    def _next_order_id(self) -> int:
        self.counter_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.counter_path, timeout=10)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS order_counters (
                    branch_id INTEGER PRIMARY KEY,
                    last_number INTEGER NOT NULL CHECK (last_number >= 1)
                )
            """)
            result = db.execute("""
                INSERT INTO order_counters (branch_id, last_number) VALUES (?, 1)
                ON CONFLICT (branch_id) DO UPDATE
                SET last_number = order_counters.last_number + 1
                WHERE order_counters.last_number < ?
                RETURNING last_number
            """, (self.branch_id, MAX_COUNTER)).fetchone()
            if result is None:
                raise OverflowError(f"Закончились номера заказов филиала {self.branch_id}")

        return self.branch_id * BRANCH_RANGE + result[0]
