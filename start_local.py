"""Запуск локального Python-стенда с RabbitMQ и PostgreSQL на VPS."""

import argparse
import io
import os
import socket
import subprocess
import sys
import sysconfig
import time
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

import pika
import psycopg2
from dotenv import dotenv_values


PROJECT = Path(__file__).resolve().parent
PYTHON = PROJECT / "python"
STATE = PYTHON / ".state"
LOOPBACK = "127.0.0.1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Локальный стенд ЛР4 с доступом к VPS через SSH")
    parser.add_argument("--port", type=int, default=8000, help="HTTP-порт приёмки")
    parser.add_argument("--registry-port", type=int, default=9000, help="Порт тестового реестра")
    parser.add_argument("--branch-id", type=int, default=1, help="Номер филиала")
    parser.add_argument("--standby", action="store_true", help="Запустить резервный ingest-2")
    parser.add_argument("--registry-config", type=Path, default=STATE / "test-registry.json")
    parser.add_argument("--counter-db", type=Path, default=STATE / "order-counters.sqlite3")
    parser.add_argument("--ssh-target", default="kefir@178.253.45.31", help="SSH-логин и хост VPS")
    parser.add_argument("--ssh-port", type=int, default=22022)
    parser.add_argument("--ssh-key", type=Path, default=Path.home() / ".ssh" / "id_ed25519")
    args = parser.parse_args()
    for port in (args.port, args.registry_port, args.ssh_port):
        if not 1 <= port <= 65535:
            parser.error("Порт должен быть от 1 до 65535")
    if args.port == args.registry_port:
        parser.error("У приёмки и реестра должны быть разные порты")
    return args


def _local_ports(http_port: int, registry_port: int) -> list[int]:
    addresses = []
    with ExitStack() as sockets:
        for port in (http_port, registry_port, 0, 0, 0, 0):
            listener = sockets.enter_context(socket.socket())
            if os.name == "nt":
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind((LOOPBACK, port))
            except OSError as error:
                raise RuntimeError(f"Локальный порт {port} недоступен: {error}") from error
            addresses.append(listener.getsockname()[1])
    return addresses[2:]


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _wait(process: subprocess.Popen, check, label: str) -> None:
    deadline = time.monotonic() + 18
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label} завершился с кодом {process.returncode}")
        if check():
            return
        time.sleep(0.2)
    raise RuntimeError(f"Не удалось дождаться запуска: {label}")


def _port_ready(port: int) -> bool:
    try:
        with socket.create_connection((LOOPBACK, port), timeout=0.3):
            return True
    except OSError:
        return False


def _ssh_credentials(ssh: list[str], target: str) -> tuple[str, str, str]:
    if target.startswith("-"):
        raise ValueError("Некорректный SSH-хост")
    reply = subprocess.check_output([
        *ssh, target,
        "sed -n -e '/^LAB4_CLONE_ADMIN_PASSWORD=/p' -e '/^LAB4_CLONE_VIEWER_PASSWORD=/p' /home/kefir/lab4/.env; "
        "sed -n '/^LAB4_AMQP_APP_PASSWORD=/p' /home/kefir/lab4/.env.rabbitmq",
    ], encoding="utf-8", timeout=15)
    values = dotenv_values(stream=io.StringIO(reply), interpolate=False)
    broker = values.get("LAB4_AMQP_APP_PASSWORD")
    reader = values.get("LAB4_CLONE_VIEWER_PASSWORD")
    writer = values.get("LAB4_CLONE_ADMIN_PASSWORD")
    if not broker or not reader or not writer:
        raise RuntimeError("В настройках ЛР4 на VPS не найдены пароли RabbitMQ или PostgreSQL")
    return broker, reader, writer


@contextmanager
def start_stand(args: argparse.Namespace):
    pg_port, amqp_port, first_port, second_port = _local_ports(args.port, args.registry_port)
    ssh = ["ssh", "-F", "none", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8",
           "-o", "IdentitiesOnly=yes", "-i", str(args.ssh_key.expanduser()), "-p", str(args.ssh_port)]
    broker_password, reader_password, writer_password = _ssh_credentials(ssh, args.ssh_target)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", LAB4_REGISTRY_HOST=LOOPBACK,
               LAB4_REGISTRY_PORT=str(args.registry_port))
    python = sys.executable
    if os.name == "nt" and sys.prefix != sys.base_prefix:
        # На Windows .venv/Scripts/python.exe может запускать отдельный процесс-редиректор.
        python = sys._base_executable
        paths = [sysconfig.get_path("purelib"), sysconfig.get_path("platlib"), os.environ.get("PYTHONPATH")]
        env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(path for path in paths if path))
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    db_env = dict(env, LAB4_PG_HOST=LOOPBACK, LAB4_PG_PORT=str(pg_port), LAB4_PG_DBNAME="avtoservice-2",
                  LAB4_AMQP_HOST=LOOPBACK, LAB4_AMQP_PORT=str(amqp_port), LAB4_AMQP_VHOST="lab4",
                  LAB4_AMQP_APP_PASSWORD=broker_password)
    ingest_env = dict(db_env, LAB4_PG_USER="lab4_viewer", LAB4_PG_PASSWORD=reader_password)
    worker_env = dict(db_env, LAB4_PG_USER="postgres", LAB4_PG_PASSWORD=writer_password)
    processes = {}
    with ExitStack() as stack:
        def launch(name, command, settings):
            process = subprocess.Popen(command, cwd=PYTHON, env=settings, creationflags=flags)
            stack.callback(_stop, process)
            processes[name] = process
            return process

        tunnel = launch("SSH", [
            *ssh, "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
            "-L", f"{LOOPBACK}:{pg_port}:{LOOPBACK}:15432", "-L", f"{LOOPBACK}:{amqp_port}:{LOOPBACK}:15673",
            args.ssh_target,
        ], env)
        _wait(tunnel, lambda: _port_ready(pg_port) and _port_ready(amqp_port), "SSH-туннель")
        with closing(psycopg2.connect(host=LOOPBACK, port=pg_port, dbname="avtoservice-2", user="lab4_viewer",
                                     password=reader_password, connect_timeout=5)) as reader, reader.cursor() as cursor:
            cursor.execute("SELECT 1 FROM public.orders LIMIT 1")

        registry = launch("реестр", [python, "-B", "-m", "lab4.registry_client.test_server",
                                    "--port", str(args.registry_port), "--config", str(args.registry_config.resolve())], env)
        _wait(registry, lambda: _port_ready(args.registry_port), "тестовый реестр")

        broker = pika.ConnectionParameters(host=LOOPBACK, port=amqp_port, virtual_host="lab4", socket_timeout=5,
                                           credentials=pika.PlainCredentials("lab4_app", broker_password))
        with pika.BlockingConnection(broker) as connection:
            connection.channel().queue_declare(queue="orders", passive=True)
        worker = launch("воркер", [python, "-B", "-m", "lab4.worker"], worker_env)
        for index, port in enumerate((first_port, second_port) if args.standby else (first_port,), 1):
            name = f"ingest-{index}"
            ingest = launch(name, [python, "-B", "-m", "lab4.ingest", "--listen", f"{LOOPBACK}:{port}",
                                   "--ingest-id", name], ingest_env)
            _wait(ingest, lambda: _port_ready(port), name)

        intake = launch("приёмка", [python, "-B", "-m", "lab4.client", "--port", str(args.port),
                                    "--branch-id", str(args.branch_id), "--counter-db", str(args.counter_db.resolve())], env)
        _wait(intake, lambda: _port_ready(args.port), "приёмка")
        if worker.poll() is not None:
            raise RuntimeError(f"Воркер завершился с кодом {worker.returncode}")
        yield processes


def main() -> None:
    args = parse_args()
    try:
        with start_stand(args) as processes:
            print(f"Приёмка: http://{LOOPBACK}:{args.port}/", flush=True)
            print(f"Настройки тестового реестра: {args.registry_config.resolve()}", flush=True)
            print("Остановка стенда: Ctrl+C", flush=True)
            while True:
                for name in ("SSH", "воркер", "приёмка"):
                    if processes[name].poll() is not None:
                        raise RuntimeError(f"Процесс «{name}» завершился")
                time.sleep(1)
    except KeyboardInterrupt:
        print("Локальный стенд остановлен.", flush=True)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, pika.exceptions.AMQPError, psycopg2.Error) as error:
        raise SystemExit(f"Не удалось запустить стенд: {error}") from error


if __name__ == "__main__":
    main()
