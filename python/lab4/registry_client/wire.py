"""Фреймы TCP-реестра: длина в сетевом порядке байт и JSON в UTF-8."""

import json
import socket
import struct
from typing import BinaryIO


HEADER = struct.Struct("!I")
MAX_MESSAGE_SIZE = 10 * 1024 * 1024


def send_message(sock: socket.socket, message: dict) -> None:
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    sock.sendall(HEADER.pack(len(body)) + body)


def read_message(reader: BinaryIO) -> dict | None:
    header = reader.read(HEADER.size)
    if not header:
        return None
    if len(header) != HEADER.size:
        raise ConnectionError("Соединение закрыто во время чтения заголовка")
    (size,) = HEADER.unpack(header)
    if not 0 < size <= MAX_MESSAGE_SIZE:
        raise ValueError("Некорректная длина сообщения реестра")
    body = reader.read(size)
    if len(body) != size:
        raise ConnectionError("Соединение закрыто во время чтения ответа")
    message = json.loads(body.decode("utf-8"))
    if not isinstance(message, dict):
        raise ValueError("Ожидался JSON-объект")
    return message
