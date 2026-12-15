"""Передача одного JSON-пакета через Linux FIFO."""

import errno
import json
import os
import select
import stat
from pathlib import Path
from time import monotonic


DEFAULT_FIFO = Path("/tmp/lab4_report.fifo")


def prepare_fifo(path: Path) -> None:
    if not hasattr(os, "mkfifo"):
        raise RuntimeError("Для отчётов через FIFO запустите оба процесса на Linux")
    try:
        os.mkfifo(path, mode=0o600)
    except FileExistsError:
        if not stat.S_ISFIFO(path.lstat().st_mode):
            raise ValueError(f"Указанный путь не является FIFO: {path}")


def send_packet(path: Path, packet: dict, timeout: float = 10.0) -> bool:
    prepare_fifo(path)
    payload = memoryview(json.dumps(packet, ensure_ascii=False).encode("utf-8") + b"\n")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError as exc:
        if exc.errno == errno.ENXIO:
            return False
        raise

    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError(f"Указанный путь не является FIFO: {path}")
        deadline = monotonic() + timeout
        while payload:
            remaining = deadline - monotonic()
            if remaining <= 0 or not select.select([], [fd], [], remaining)[1]:
                raise TimeoutError(f"Истекло время передачи отчёта через FIFO: {path}")
            try:
                sent = os.write(fd, payload)
            except BlockingIOError:
                continue
            payload = payload[sent:]
    finally:
        os.close(fd)
    return True


def read_packet(path: Path, *, timeout: float | None = None) -> dict | None:
    prepare_fifo(path)
    flags = os.O_RDONLY | os.O_NOFOLLOW
    if timeout is not None:
        flags |= os.O_NONBLOCK
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISFIFO(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"Указанный путь не является FIFO: {path}")
        if timeout is not None:
            if not select.select([fd], [], [], timeout)[0]:
                return None
            os.set_blocking(fd, True)
        data = stream.readline()
    if not data.endswith(b"\n"):
        raise ValueError("FIFO закрылся до получения полного пакета отчёта")
    packet = json.loads(data)
    if not isinstance(packet, dict):
        raise ValueError("Ожидался JSON-объект с пакетом отчёта")
    return packet
