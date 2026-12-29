"""Lógica de la pasarela: presupuesto, caché, elección de modelo y respaldo.

El estado está en memoria (una sola réplica). En AWS pasa a DynamoDB y S3 Vectors.
"""
import math
import re
import threading
import time
from collections import deque

from .providers import CAPABLE, ECONOMY, ProviderError, estimate_tokens

MAX_TOKENS = 300
HARD_HINTS = re.compile(r"\b(compara|analiza|diseña|explica por qué|arquitectura|código|optimiza)\b", re.I)


class BudgetExceeded(Exception):
    pass


class ModelsUnavailable(Exception):
    pass


class Ledger:
    """Reserva el costo máximo antes de llamar y lo ajusta después."""

    def __init__(self, budgets: dict):
        self.budgets = budgets
        self.spent = {team: 0 for team in budgets}
        self.lock = threading.Lock()

    def reserve(self, team: str, amount: int) -> None:
        with self.lock:
            if self.spent.get(team, 0) + amount > self.budgets.get(team, 0):
                raise BudgetExceeded(team)
            self.spent[team] = self.spent.get(team, 0) + amount

    def settle(self, team: str, reserved: int, actual: int) -> None:
        with self.lock:
            self.spent[team] += actual - reserved


def cosine(a: dict, b: dict) -> float:
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm if norm else 0.0


class SemanticCache:
    """Una caché por equipo, para que nadie reciba respuestas de otro."""

    def __init__(self, threshold: float, size: int = 200):
        self.threshold = threshold
        self.size = size
        self.items: dict = {}

    def get(self, team: str, vector: dict):
        for stored, text in list(self.items.get(team, ())):
            if cosine(vector, stored) >= self.threshold:
                return text
        return None

    def put(self, team: str, vector: dict, text: str) -> None:
        self.items.setdefault(team, deque(maxlen=self.size)).append((vector, text))


class Breaker:
    """Tras varios fallos seguidos deja de llamar al modelo durante un tiempo."""

    def __init__(self, failures: int = 3, cooldown: float = 30.0, clock=time.monotonic):
        self.limit, self.cooldown, self.clock = failures, cooldown, clock
        self.failures, self.opened_at = 0, None

    def allows(self) -> bool:
        return self.opened_at is None or self.clock() - self.opened_at >= self.cooldown

    def ok(self) -> None:
        self.failures, self.opened_at = 0, None

    def fail(self) -> None:
        self.failures += 1
        if self.failures >= self.limit:
            self.opened_at = self.clock()


def choose(prompt: str):
    return CAPABLE if len(prompt) > 280 or HARD_HINTS.search(prompt) else ECONOMY


class Gateway:
    def __init__(self, provider, ledger: Ledger, cache: SemanticCache):
        self.provider, self.ledger, self.cache = provider, ledger, cache
        self.breakers = {m.tier: Breaker() for m in (ECONOMY, CAPABLE)}
        self.primary_down: str | None = None   # simulacro
        self.requests: deque = deque(maxlen=1000)

    def _record(self, team, status, tier, cost, cached, started) -> None:
        self.requests.append({
            "team": team, "status": status, "tier": tier, "cost": cost,
            "cached": cached, "ms": (time.perf_counter() - started) * 1000,
        })

    def chat(self, team: str, prompt: str) -> dict:
        started = time.perf_counter()
        # Sin presupuesto disponible no se gasta ni siquiera en el embedding.
        if self.ledger.spent.get(team, 0) >= self.ledger.budgets.get(team, 0):
            self._record(team, "rejected", None, 0, False, started)
            raise BudgetExceeded(team)

        try:
            vector = self.provider.embed(prompt)
        except Exception:
            vector = None   # sin caché se sigue atendiendo
        hit = self.cache.get(team, vector) if vector else None
        if hit is not None:
            self._record(team, "ok", None, 0, True, started)
            return {"text": hit, "model": None, "cost_usd": 0.0, "cached": True, "fallback": False}

        primary = choose(prompt)
        backup = ECONOMY if primary is CAPABLE else CAPABLE
        for model in (primary, backup):
            breaker = self.breakers[model.tier]
            if not breaker.allows():
                continue
            reserved = model.cost(estimate_tokens(prompt) * 2, MAX_TOKENS)
            try:
                self.ledger.reserve(team, reserved)
            except BudgetExceeded:
                self._record(team, "rejected", model.tier, 0, False, started)
                raise
            try:
                if self.primary_down == model.tier:
                    raise ProviderError("simulacro")
                answer = self.provider.complete(model, prompt, MAX_TOKENS)
            except ProviderError:
                self.ledger.settle(team, reserved, 0)
                breaker.fail()
                continue
            cost = model.cost(answer.tokens_in, answer.tokens_out)
            self.ledger.settle(team, reserved, cost)
            breaker.ok()
            if vector:
                self.cache.put(team, vector, answer.text)
            self._record(team, "ok", model.tier, cost, False, started)
            return {"text": answer.text, "model": model.tier, "cost_usd": cost / 1e6,
                    "cached": False, "fallback": model is not primary}

        self._record(team, "error", primary.tier, 0, False, started)
        raise ModelsUnavailable()

    def teams(self) -> list:
        return [{"team": t, "spent_usd": self.ledger.spent.get(t, 0) / 1e6, "budget_usd": b / 1e6}
                for t, b in self.ledger.budgets.items()]

    def metrics(self) -> dict:
        rows = list(self.requests)
        times = sorted(r["ms"] for r in rows)
        total = len(rows)
        return {
            "requests": total,
            "cache_rate": sum(r["cached"] for r in rows) / total if total else 0,
            "error_rate": sum(r["status"] == "error" for r in rows) / total if total else 0,
            "rejected": sum(r["status"] == "rejected" for r in rows),
            "p95_ms": times[math.ceil(0.95 * total) - 1] if total else 0,
        }
