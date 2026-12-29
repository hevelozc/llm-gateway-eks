import pytest
from fastapi.testclient import TestClient

from gateway import config, core
from gateway.app import create_app
from gateway.providers import MockProvider, ProviderError

SETTINGS = config.Settings(
    team_keys={"k-soporte": "soporte", "k-ventas": "ventas", "k-pobre": "pobre"},
    budgets={"soporte": 1_000_000, "ventas": 1_000_000, "pobre": 0},
    admin_key="k-admin", provider="mock", cache_threshold=0.85, region="us-east-2",
)


@pytest.fixture
def client():
    return TestClient(create_app(SETTINGS))


def ask(client, prompt, key="k-soporte"):
    return client.post("/api/chat", json={"prompt": prompt}, headers={"X-Api-Key": key})


def test_rechaza_clave_invalida(client):
    assert ask(client, "hola", key="otra").status_code == 401


def test_rutas_de_administrador_exigen_clave(client):
    assert client.get("/api/teams").status_code == 401
    assert client.post("/api/drill", json={"down": "capaz"}).status_code == 401


def test_elige_modelo_segun_dificultad(client):
    assert ask(client, "¿Cuál es el horario?").json()["model"] == "economico"
    assert ask(client, "Compara dos diseños de base de datos").json()["model"] == "capaz"


def test_cache_por_equipo(client):
    ask(client, "horario de atención de la tienda")
    assert ask(client, "horario de atención de la tienda").json()["cached"] is True
    assert ask(client, "horario de atención de la tienda", key="k-ventas").json()["cached"] is False


def test_sin_presupuesto_responde_429(client):
    assert ask(client, "hola mundo", key="k-pobre").status_code == 429


def test_usa_respaldo_si_cae_el_principal(client):
    client.post("/api/drill", json={"down": "economico"}, headers={"X-Admin-Key": "k-admin"})
    body = ask(client, "¿Dónde están ubicados?").json()
    assert (body["model"], body["fallback"]) == ("capaz", True)


def test_fallo_del_modelo_no_cobra():
    class Broken(MockProvider):
        def complete(self, *args):
            raise ProviderError("caido")

    ledger = core.Ledger({"soporte": 1_000_000})
    gw = core.Gateway(Broken(), ledger, core.SemanticCache(0.85))
    with pytest.raises(core.ModelsUnavailable):
        gw.chat("soporte", "hola mundo")
    assert ledger.spent["soporte"] == 0


def test_la_reserva_no_permite_superar_el_tope():
    ledger = core.Ledger({"soporte": 100})
    ledger.reserve("soporte", 80)
    with pytest.raises(core.BudgetExceeded):
        ledger.reserve("soporte", 30)


def test_el_cortacircuito_se_abre_y_se_recupera():
    now = [0.0]
    breaker = core.Breaker(failures=2, cooldown=10, clock=lambda: now[0])
    breaker.fail()
    breaker.fail()
    assert not breaker.allows()
    now[0] = 11
    assert breaker.allows()
