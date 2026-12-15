"""HTTP-интерфейс приёмки и отправка заказа в ingest."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from pathlib import Path
from threading import Event, Thread
from typing import Annotated, Literal, get_args
from uuid import UUID

import grpc
from fastapi import FastAPI, HTTPException, Path as PathParameter, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, PositiveInt

from lab4.client.catalog import Catalog
from lab4.client.ingest_gateway import IngestCallError, IngestGateway
from lab4.client.order_identifiers import OrderIdentifiers
from lab4.client.outbox import OrderOutbox, OrderPendingError, OutboxFullError, Submission, SubmissionEvent
from lab4.grpc_api.avtoservice_pb2 import OrderRow
from lab4.registry_client import RegistryClient


OrderStatus = Literal["ожидание", "в работе", "выполнен"]
ORDER_STATUSES = get_args(OrderStatus)
INT32_MAX = 2**31 - 1
OrderId = Annotated[int, PathParameter(gt=0, le=INT32_MAX)]
EventId = Annotated[int | None, Query(ge=0, le=2**63 - 1)]


class ServiceSelection(BaseModel):
    service_id: PositiveInt
    quantity: int = Field(ge=1, le=INT32_MAX)


class NewOrder(BaseModel):
    car_id: PositiveInt
    mechanic_id: PositiveInt
    order_date: date = Field(default_factory=date.today)
    status: OrderStatus = "ожидание"
    services: list[ServiceSelection] = Field(min_length=1)


class OrderEdit(BaseModel):
    order_version: int = Field(ge=0, lt=INT32_MAX)
    mechanic_id: PositiveInt
    status: OrderStatus
    services: list[ServiceSelection]


class StoredService(ServiceSelection):
    label: str


class StoredOrder(BaseModel):
    order_id: int
    order_date: date
    order_version: int
    status: OrderStatus
    car_id: int
    car_label: str
    mechanic_id: int
    mechanic_label: str
    services: list[StoredService]


def _quantities(services: list[ServiceSelection]) -> dict[int, int]:
    quantities = {item.service_id: item.quantity for item in services}
    if len(quantities) != len(services):
        raise HTTPException(422, "Укажи каждую услугу один раз")
    return quantities


def create_app(
    catalog: Catalog, identifiers: OrderIdentifiers, ingest_address: str, registry: RegistryClient | None = None,
) -> FastAPI:
    gateway = IngestGateway(ingest_address, registry)
    outbox = OrderOutbox(identifiers.counter_path, identifiers.branch_id, gateway)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop = Event()
        retry_thread = Thread(target=outbox.retry_pending, args=(stop,), name="order-outbox")
        retry_thread.start()
        try:
            yield
        finally:
            stop.set()
            await asyncio.to_thread(retry_thread.join)

    app = FastAPI(title="Приёмка автосервиса", lifespan=lifespan)

    def stored_order(order_id: int) -> OrderRow:
        try:
            order = gateway.get_order(order_id, lambda previous, current: outbox.record_switch(order_id, previous, current))
        except grpc.RpcError as error:
            if error.code() == grpc.StatusCode.NOT_FOUND:
                raise HTTPException(404, f"Заказ №{order_id} не найден") from error
            raise HTTPException(503, f"Не удалось загрузить заказ №{order_id} через ingest") from error
        except IngestCallError as error:
            raise HTTPException(503, f"Не удалось загрузить заказ №{order_id} через ingest") from error
        if order.order_id != order_id:
            raise HTTPException(502, "Сервер приёма вернул другой заказ")
        return order

    def submit(order: OrderRow) -> Submission:
        try:
            return outbox.submit(order)
        except OrderPendingError as error:
            raise HTTPException(409, "У этого заказа уже есть отправка, которая ждёт RowAck") from error
        except OutboxFullError as error:
            raise HTTPException(429, "Буфер отправок заполнен. Дождись подтверждений") from error

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(Path(__file__).with_name("intake.html"), media_type="text/html")

    @app.get("/api/catalog")
    def get_catalog():
        return {**catalog.options(), "statuses": ORDER_STATUSES}

    @app.post("/api/orders", status_code=status.HTTP_202_ACCEPTED)
    def create_order(request: NewOrder) -> Submission:
        try:
            draft = catalog.draft(request.car_id, request.mechanic_id, _quantities(request.services))
        except KeyError:
            raise HTTPException(422, "Автомобиль, механик или услуга отсутствуют в справочнике") from None

        draft.order_date = request.order_date.isoformat()
        draft.status = request.status
        return submit(identifiers.prepare_new_order(draft))

    @app.get("/api/submissions/{send_id}")
    def get_submission(send_id: UUID) -> Submission:
        submission = outbox.get(str(send_id))
        if submission is None:
            raise HTTPException(404, "Отправка не найдена")
        return submission

    @app.get("/api/submission-events")
    def submission_events(before: EventId = None) -> list[SubmissionEvent]:
        return outbox.events(before=before)

    @app.websocket("/ws/submission-events")
    async def stream_submission_events(websocket: WebSocket, after: EventId = None) -> None:
        origin = websocket.headers.get("origin")
        scheme = "https" if websocket.url.scheme == "wss" else "http"
        if origin and origin != f"{scheme}://{websocket.url.netloc}":
            await websocket.close(code=1008)
            return
        await websocket.accept()
        cursor = after
        first = True
        try:
            while True:
                events = await asyncio.to_thread(outbox.events, after=cursor)
                if first or events:
                    await websocket.send_json([asdict(event) for event in events])
                    first = False
                if events:
                    cursor = max(event.event_id for event in events)
                elif cursor is None:
                    cursor = 0
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=0.75)
                except TimeoutError:
                    continue
                if message["type"] == "websocket.disconnect":
                    return
        except WebSocketDisconnect:
            return

    @app.get("/api/orders/{order_id}")
    def get_order(order_id: OrderId) -> StoredOrder:
        order = stored_order(order_id)
        return StoredOrder(
            order_id=order.order_id, order_date=date.fromisoformat(order.order_date),
            order_version=order.order_version, status=order.status,
            car_id=order.car_id, car_label=f"{order.make} {order.model} · {order.plate} · {order.client_name}",
            mechanic_id=order.mechanic_id, mechanic_label=order.mechanic_name,
            services=[
                StoredService(service_id=item.service_id, quantity=item.quantity, label=f"{item.name} · {item.price} ₽")
                for item in order.services
            ],
        )

    @app.put("/api/orders/{order_id}", status_code=status.HTTP_202_ACCEPTED)
    def edit_order(order_id: OrderId, request: OrderEdit) -> Submission:
        current = stored_order(order_id)
        if current.order_version != request.order_version:
            raise HTTPException(409, "Заказ уже изменился. Открой его заново")
        if ORDER_STATUSES.index(request.status) < ORDER_STATUSES.index(current.status):
            raise HTTPException(422, "Статус заказа нельзя перевести назад")

        try:
            services = catalog.select_services(_quantities(request.services), current.services)
            if request.mechanic_id != current.mechanic_id:
                catalog.assign_mechanic(current, request.mechanic_id)
        except KeyError:
            raise HTTPException(422, "Механик или услуга отсутствуют в справочнике") from None

        current.status = request.status
        current.ClearField("services")
        current.services.extend(services)
        return submit(identifiers.prepare_edit(current))

    return app
