"""API HTTP y panel web."""
import hmac
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, core, providers


class ChatIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


class DrillIn(BaseModel):
    down: str | None = Field(default=None, pattern="^(economico|capaz)$")


def create_app(settings: config.Settings | None = None) -> FastAPI:
    s = settings or config.load()
    provider = providers.BedrockProvider(s.region) if s.provider == "bedrock" else providers.MockProvider()
    gw = core.Gateway(provider, core.Ledger(s.budgets), core.SemanticCache(s.cache_threshold))
    app = FastAPI(title="LLM Gateway", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.gateway = gw

    def team(x_api_key: str = Header(default="")) -> str:
        for key, name in s.team_keys.items():
            if hmac.compare_digest(x_api_key.encode(), key.encode()):
                return name
        raise HTTPException(401, "Clave de equipo no válida")

    def admin(x_admin_key: str = Header(default="")) -> None:
        if not s.admin_key or not hmac.compare_digest(x_admin_key.encode(), s.admin_key.encode()):
            raise HTTPException(401, "Clave de administrador no válida")

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.post("/api/chat")
    def chat(body: ChatIn, name: str = Depends(team)):
        try:
            return gw.chat(name, body.prompt)
        except core.BudgetExceeded:
            raise HTTPException(429, "Presupuesto del equipo agotado")
        except core.ModelsUnavailable:
            raise HTTPException(503, "Ningún modelo está disponible")

    @app.get("/api/teams", dependencies=[Depends(admin)])
    def teams():
        return gw.teams()

    @app.get("/api/metrics", dependencies=[Depends(admin)])
    def metrics():
        return gw.metrics()

    @app.post("/api/drill", dependencies=[Depends(admin)])
    def drill(body: DrillIn):
        gw.primary_down = body.down
        return {"down": gw.primary_down}

    panel = Path(__file__).resolve().parent.parent / "panel"
    app.mount("/", StaticFiles(directory=panel, html=True), name="panel")
    return app
