"""Локальный TCP-реестр для прогона Python-стенда ЛР4."""

import argparse
import json
import socketserver
import time
from pathlib import Path
from threading import TIMEOUT_MAX, Lock
from typing import get_args

from lab4.registry_client import DEFAULT_REPORT_INTERVAL, Role
from lab4.registry_client.wire import read_message, send_message


DEFAULT_CONFIG = {
    "version": 1,
    "heartbeat_interval": 2,
    "report_interval": DEFAULT_REPORT_INTERVAL,
    "ingest_enabled": {},
    "worker_enabled": {},
}
ROLES = get_args(Role)


class RegistryHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        try:
            while (message := read_message(self.rfile)) is not None:
                send_message(self.request, self.server.reply(message))
        except (OSError, ValueError):
            return


class TestRegistry(socketserver.ThreadingTCPServer):
    __test__ = False
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, port: int, config_path: Path) -> None:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        if not config_path.exists():
            config_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n", encoding="utf-8")
        self._config_path = config_path
        self._config = self._read_config()
        self._lock = Lock()
        self._nodes: dict[str, tuple[dict, float]] = {}
        super().__init__(("127.0.0.1", port), RegistryHandler)

    def _read_config(self) -> dict:
        config = json.loads(self._config_path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or type(config.get("version")) is not int or config["version"] < 1:
            raise ValueError("В конфигурации тестового реестра нужен положительный version")
        config = {**DEFAULT_CONFIG, **config}
        for key in ("heartbeat_interval", "report_interval"):
            interval = config[key]
            if type(interval) not in (int, float) or not 0 < interval <= TIMEOUT_MAX:
                raise ValueError(f"Некорректный параметр {key}")
        for key in ("ingest_enabled", "worker_enabled"):
            flags = config[key]
            if not isinstance(flags, dict) or any(type(value) is not bool for value in flags.values()):
                raise ValueError(f"Некорректный параметр {key}")
        return config

    def reply(self, message: dict) -> dict:
        with self._lock:
            try:
                config = self._read_config()
            except (OSError, ValueError):
                config = self._config  # Редактор может временно оставить неполный JSON.
            if config["version"] > self._config["version"]:
                self._config = config
            version = self._config["version"]
            node_id = message.get("node_id")
            now = time.monotonic()
            expiry = now - 3 * self._config["heartbeat_interval"]
            if message.get("type") == "REGISTER":
                role = message.get("role")
                if not isinstance(node_id, str) or not node_id or role not in ROLES:
                    return {"type": "ERROR", "message": "Некорректная регистрация"}
                entry = {"node_id": node_id, "role": role}
                host, port = message.get("host"), message.get("port")
                if isinstance(host, str) and host and type(port) is int and 1 <= port <= 65535:
                    entry.update(host=host, port=port)
                elif role == "ingest":
                    return {"type": "ERROR", "message": "Укажи адрес ingest"}
                self._nodes[node_id] = entry, now
                return {"type": "REGISTER_OK", "config_version": version, "config": self._config}
            if message.get("type") == "HEARTBEAT" and isinstance(node_id, str) and node_id in self._nodes:
                entry, _ = self._nodes[node_id]
                self._nodes[node_id] = entry, now
                response = {"type": "HEARTBEAT_ACK", "config_version": version}
                if message.get("config_version") != version:
                    response["config"] = self._config
                return response
            if message.get("type") == "LIST":
                role = message.get("role")
                if role not in ROLES:
                    return {"type": "ERROR", "message": "Некорректная роль"}
                flags = self._config[f"{role}_enabled"] if role in ("ingest", "worker") else {}
                return {"type": "NODES", "nodes": [
                    entry for node, (entry, seen) in sorted(self._nodes.items())
                    if entry["role"] == role and seen >= expiry and flags.get(node, True)
                ]}
            return {"type": "ERROR", "message": "Требуется регистрация или допустимая команда"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Локальный тестовый реестр ЛР4")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        with TestRegistry(args.port, args.config) as registry:
            print(f"Тестовый реестр: 127.0.0.1:{registry.server_address[1]}", flush=True)
            try:
                registry.serve_forever()
            except KeyboardInterrupt:
                pass
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
