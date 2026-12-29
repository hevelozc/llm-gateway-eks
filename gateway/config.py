"""Configuración leída del entorno. Ningún secreto vive en el código."""
import os
from dataclasses import dataclass


def _pairs(raw: str) -> dict:
    return dict(p.split(":", 1) for p in raw.split(",") if ":" in p)


@dataclass(frozen=True)
class Settings:
    team_keys: dict      # clave -> equipo
    budgets: dict        # equipo -> presupuesto en micro-USD
    admin_key: str
    provider: str
    cache_threshold: float
    region: str


def load() -> Settings:
    keys = _pairs(os.environ.get("TEAM_KEYS", ""))
    budgets = _pairs(os.environ.get("TEAM_BUDGETS_USD", ""))
    return Settings(
        team_keys={key: team for team, key in keys.items()},
        budgets={team: int(float(v) * 1_000_000) for team, v in budgets.items()},
        admin_key=os.environ.get("ADMIN_KEY", ""),
        provider=os.environ.get("PROVIDER", "mock"),
        cache_threshold=float(os.environ.get("CACHE_THRESHOLD", "0.85")),
        region=os.environ.get("AWS_REGION", "us-east-2"),
    )
