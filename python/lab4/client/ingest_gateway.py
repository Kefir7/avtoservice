"""Общий выбор ingest для чтения заказов и отправки из буфера."""

import time
from collections.abc import Callable
from threading import Lock
from typing import TypeVar

import grpc

from lab4.grpc_api.avtoservice_pb2 import GetOrderRequest, OrderRow, RowAck
from lab4.grpc_api.avtoservice_pb2_grpc import OrderIngestStub
from lab4.registry_client import IngestNode, RegistryClient


RPC_TIMEOUT = 10
RETRYABLE = (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED)
SwitchCallback = Callable[[str, str], None]
Result = TypeVar("Result")


class IngestCallError(Exception):
    """Запрос остался без ответа от доступного ingest."""


class IngestGateway:
    def __init__(self, address: str, registry: RegistryClient | None = None) -> None:
        self._static = IngestNode(address, address)
        self._registry = registry
        self._active: str | None = None
        self._lock = Lock()

    def get_order(self, order_id: int, on_switch: SwitchCallback) -> OrderRow:
        return self._call(
            lambda stub, timeout: stub.GetOrder(GetOrderRequest(order_id=order_id), timeout=timeout), on_switch,
        )

    def submit_order(self, order: OrderRow, on_switch: SwitchCallback) -> RowAck:
        def send(stub: OrderIngestStub, timeout: float) -> RowAck:
            acknowledgements = stub.SubmitOrders(iter((order,)), timeout=timeout)
            reply = next(acknowledgements, None)
            if reply is None or (reply.order_id, reply.send_id, reply.status) != (
                order.order_id, order.send_id, RowAck.ACCEPTED,
            ):
                raise IngestCallError("INVALID_ACK")
            return reply

        return self._call(send, on_switch)

    def _call(
        self, invoke: Callable[[OrderIngestStub, float], Result], on_switch: SwitchCallback
    ) -> Result:
        nodes = self._registry.ingest_nodes if self._registry is not None and self._registry.configured else (self._static,)
        if not nodes:
            raise IngestCallError("NO_INGEST")
        with self._lock:
            if self._active is None:
                self._active = nodes[0].node_id
            previous = self._active
        candidates = sorted(nodes, key=lambda node: node.node_id != previous)
        deadline = time.monotonic() + RPC_TIMEOUT
        last_error: grpc.RpcError | IngestCallError = IngestCallError("DEADLINE_EXCEEDED")
        for index, node in enumerate(candidates):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                with grpc.insecure_channel(node.address) as channel:
                    result = invoke(OrderIngestStub(channel), remaining / (len(candidates) - index))
            except grpc.RpcError as error:
                if error.code() not in RETRYABLE:
                    self._activate(previous, node.node_id, on_switch)
                    raise
                last_error = error
            except IngestCallError as error:
                last_error = error
            else:
                self._activate(previous, node.node_id, on_switch)
                return result
        raise last_error

    def _activate(self, previous: str, node_id: str, on_switch: SwitchCallback) -> None:
        with self._lock:
            if self._active == previous and previous != node_id:
                self._active = node_id
                on_switch(previous, node_id)
