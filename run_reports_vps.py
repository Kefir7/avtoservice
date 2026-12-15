"""Запуск отчётов на VPS с настройками PostgreSQL из существующего .env."""

import argparse
import os
import sys
from pathlib import Path

from dotenv import dotenv_values


def main() -> None:
    parser = argparse.ArgumentParser(description="Запуск отчёта на VPS")
    parser.add_argument("process", choices=("service", "writer"))
    parser.add_argument("options", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    environment = os.environ.copy()
    settings = dotenv_values(root / ".env", interpolate=False)
    default_user = "lab4_viewer" if args.process == "service" else "postgres"
    for name, default in (
        ("LAB4_PG_HOST", "127.0.0.1"),
        ("LAB4_PG_PORT", "15432"),
        ("LAB4_PG_DBNAME", "avtoservice-2"),
        ("LAB4_PG_USER", default_user),
    ):
        environment.setdefault(name, settings.get(name) or default)
    clone_passwords = {
        "lab4_viewer": "LAB4_CLONE_VIEWER_PASSWORD",
        "postgres": "LAB4_CLONE_ADMIN_PASSWORD",
    }
    password_key = clone_passwords.get(environment["LAB4_PG_USER"], "LAB4_PG_APP_PASSWORD")
    password = settings.get("LAB4_PG_PASSWORD") or settings.get(password_key)
    if password:
        environment.setdefault("LAB4_PG_PASSWORD", password)

    if args.process == "writer" and not environment.get("LAB4_AMQP_APP_PASSWORD"):
        rabbit_settings = dotenv_values(root / ".env.rabbitmq", interpolate=False)
        rabbit_password = settings.get("LAB4_AMQP_APP_PASSWORD") or rabbit_settings.get("LAB4_AMQP_APP_PASSWORD")
        if rabbit_password:
            environment["LAB4_AMQP_APP_PASSWORD"] = rabbit_password

    module = "lab4.reports.service" if args.process == "service" else "lab4.reports.xlsx_writer"
    os.chdir(root / "python")
    os.execve(sys.executable, [sys.executable, "-m", module, *args.options], environment)


if __name__ == "__main__":
    main()
