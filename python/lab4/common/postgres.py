"""Настройки подключения компонентов ЛР4 к PostgreSQL."""

from lab4.common.config import load_settings


def connection_options() -> dict[str, str | int]:
    config = load_settings()
    password = config.get("LAB4_PG_PASSWORD") or config.get("LAB4_PG_APP_PASSWORD")
    if not password:
        raise ValueError("Укажите LAB4_PG_PASSWORD или LAB4_PG_APP_PASSWORD в Project/.env или в окружении")
    return {
        "host": config.get("LAB4_PG_HOST") or config.get("LAB4_BIND_IP") or "127.0.0.1",
        "port": int(config.get("LAB4_PG_PORT") or "15432"),
        "dbname": config.get("LAB4_PG_DBNAME") or "avtoservice_lab4",
        "user": config.get("LAB4_PG_USER") or "lab4_app",
        "password": password,
        "connect_timeout": 5,
    }
