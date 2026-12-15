"""Настройки из окружения и файла Project/.env."""

import os
from collections import ChainMap
from pathlib import Path

from dotenv import dotenv_values


PROJECT = Path(__file__).resolve().parents[3]


def load_settings():
    return ChainMap(os.environ, dotenv_values(PROJECT / ".env", interpolate=False))
