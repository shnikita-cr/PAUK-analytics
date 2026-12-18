"""Connection settings from the repository dotenv file."""
from dotenv import dotenv_values

from config import ROOT


def optional(name: str) -> str | None:
    return dotenv_values(ROOT / ".env").get(name) or None


def required(name: str) -> str:
    value = optional(name)
    if value is None:
        raise ValueError(f"Missing .env setting: {name}")
    return value
