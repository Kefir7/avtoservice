"""Регистрация Python-процессов, heartbeat и обмен настройками с Go-реестром."""

import logging
import socket
import time
from dataclasses import dataclass
from threading import TIMEOUT_MAX, Event, Thread
from typing import BinaryIO, Literal

from lab4.common.config import load_settings
from lab4.registry_client.wire import read_message, send_message


LOGGER = logging.getLogger(__name__)
SOCKET_TIMEOUT = 3
RETRY_DELAY = 1
LIST_INTERVAL = 5
DEFAULT_REPORT_INTERVAL = 60
Role = Literal["client", "ingest", "worker", "report_service", "xlsx_writer"]


@dataclass(frozen=True)
class RuntimeConfig:
    version: int = 0
    heartbeat_interval: float = 2
    enabled: bool = True
    report_interval: float = DEFAULT_REPORT_INTERVAL


@dataclass(frozen=True)
class IngestNode:
    node_id: str
    address: str


def _exchange(sock: socket.socket, reader: BinaryIO, message: dict, response_type: str) -> dict:
    send_message(sock, message)
    response = read_message(reader)
    if response is None:
        raise ConnectionError("Реестр закрыл соединение")
    if response.get("type") != response_type:
        raise ValueError(f"Ожидался ответ {response_type}")
    return response


class RegistryClient:
    def __init__(
        self, node_id: str, role: Role, *, host: str | None = None, port: int | None = None
    ) -> None:
        settings = load_settings()
        registry_host = settings.get("LAB4_REGISTRY_HOST")
        self._endpoint: tuple[str, int] | None = None
        if registry_host:
            registry_port = int(settings.get("LAB4_REGISTRY_PORT") or "9000")
            if not 1 <= registry_port <= 65535:
                raise ValueError("LAB4_REGISTRY_PORT должен быть от 1 до 65535")
            self._endpoint = registry_host, registry_port
        self._registration = {"type": "REGISTER", "node_id": node_id, "role": role}
        if host is not None and port is not None:
            self._registration.update(host=host, port=port)
        self.node_id = node_id
        self.role = role
        self.config = RuntimeConfig()
        self.ingest_nodes: tuple[IngestNode, ...] = ()
        self._stop = Event()
        self._thread: Thread | None = None

    @property
    def configured(self) -> bool:
        return self._endpoint is not None

    def __enter__(self) -> "RegistryClient":
        if self._endpoint:
            self._thread = Thread(target=self._run, args=(self._endpoint,), name="registry-client")
            self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    def _run(self, endpoint: tuple[str, int]) -> None:
        while not self._stop.is_set():
            try:
                with socket.create_connection(endpoint, timeout=SOCKET_TIMEOUT) as sock, sock.makefile("rb") as reader:
                    reply = _exchange(sock, reader, self._registration, "REGISTER_OK")
                    self._apply_config(reply)
                    LOGGER.info("%s зарегистрирован в реестре", self.node_id)
                    self._watch(sock, reader)
            except (OSError, ValueError) as error:
                if not self._stop.is_set():
                    LOGGER.warning("%s потерял связь с реестром: %s. Повтор подключения", self.node_id, error)
                self._stop.wait(RETRY_DELAY)

    def _watch(self, sock: socket.socket, reader: BinaryIO) -> None:
        heartbeat_at = time.monotonic() + self.config.heartbeat_interval
        list_at = time.monotonic() if self.role == "client" else float("inf")
        while not self._stop.wait(max(0, min(heartbeat_at, list_at) - time.monotonic())):
            if time.monotonic() >= heartbeat_at:
                version = self.config.version
                reply = _exchange(sock, reader, {
                    "type": "HEARTBEAT", "node_id": self.node_id, "config_version": version,
                }, "HEARTBEAT_ACK")
                self._apply_config(reply)
                heartbeat_at = time.monotonic() + self.config.heartbeat_interval
                if self.role == "client" and self.config.version != version:
                    list_at = time.monotonic()
            if time.monotonic() >= list_at:
                self.ingest_nodes = self._list_ingest(sock, reader)
                list_at = time.monotonic() + LIST_INTERVAL

    @staticmethod
    def _list_ingest(sock: socket.socket, reader: BinaryIO) -> tuple[IngestNode, ...]:
        reply = _exchange(sock, reader, {"type": "LIST", "role": "ingest"}, "NODES")
        rows = reply.get("nodes")
        if not isinstance(rows, list):
            raise ValueError("Реестр не прислал список ingest")
        nodes = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Некорректная запись ingest в реестре")
            node_id, host, port = row.get("node_id"), row.get("host"), row.get("port")
            if (not isinstance(node_id, str) or not node_id or not isinstance(host, str) or not host
                    or type(port) is not int or not 1 <= port <= 65535):
                raise ValueError("Некорректный адрес ingest в реестре")
            if ":" in host and not host.startswith("["):
                host = f"[{host}]"
            nodes[node_id] = IngestNode(node_id, f"{host}:{port}")
        return tuple(nodes.values())

    def _apply_config(self, reply: dict) -> None:
        version = reply.get("config_version")
        if type(version) is not int or version < 1:
            raise ValueError("Некорректная версия конфигурации")
        if version <= self.config.version:
            return
        config = reply.get("config")
        if not isinstance(config, dict):
            raise ValueError("Реестр не прислал новую конфигурацию")
        interval = config.get("heartbeat_interval", 2)
        if type(interval) not in (int, float) or not 0 < interval <= TIMEOUT_MAX:
            raise ValueError("Некорректный интервал heartbeat")
        report_interval = config.get("report_interval", DEFAULT_REPORT_INTERVAL)
        if type(report_interval) not in (int, float) or not 0 < report_interval <= TIMEOUT_MAX:
            raise ValueError("Некорректный параметр report_interval")
        enabled = True
        if self.role in ("ingest", "worker"):
            flags = config.get(f"{self.role}_enabled", {})
            if not isinstance(flags, dict) or type(flags.get(self.node_id, True)) is not bool:
                raise ValueError(f"Некорректный параметр {self.role}_enabled")
            enabled = flags.get(self.node_id, True)
        self.config = RuntimeConfig(version, interval, enabled, report_interval)
        LOGGER.info("%s применил конфигурацию v%s (heartbeat=%s с, enabled=%s, report_interval=%s с)",
                    self.node_id, version, interval, enabled, report_interval)
