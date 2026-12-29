"""Modelos disponibles y proveedores (simulado y Amazon Bedrock)."""
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    tier: str
    model_id: str
    input_price: float   # USD por millón de tokens
    output_price: float

    def cost(self, tokens_in: int, tokens_out: int) -> int:
        """Costo en micro-USD, redondeado hacia arriba."""
        return math.ceil(tokens_in * self.input_price + tokens_out * self.output_price)


# Precios de referencia: confirmarlos en la página de precios de Bedrock antes de desplegar.
ECONOMY = Model("economico", "us.amazon.nova-lite-v1:0", 0.06, 0.24)
CAPABLE = Model("capaz", "us.amazon.nova-pro-v1:0", 0.80, 3.20)


@dataclass(frozen=True)
class Answer:
    text: str
    tokens_in: int
    tokens_out: int


class ProviderError(Exception):
    pass


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _words(text: str) -> dict:
    counts: dict = {}
    for word in re.findall(r"\w{3,}", text.lower()):
        counts[word] = counts.get(word, 0) + 1
    return counts


class MockProvider:
    """Respuestas y embeddings simulados para desarrollar sin costo."""

    def complete(self, model: Model, prompt: str, max_tokens: int) -> Answer:
        text = f"[respuesta simulada del modelo {model.tier}]"
        return Answer(text, estimate_tokens(prompt), estimate_tokens(text))

    def embed(self, text: str) -> dict:
        return _words(text)


class BedrockProvider:
    """Llama a Amazon Bedrock con las credenciales del rol (sin llaves en el código)."""

    def __init__(self, region: str):
        import boto3

        self.client = boto3.client("bedrock-runtime", region_name=region)

    def complete(self, model: Model, prompt: str, max_tokens: int) -> Answer:
        try:
            r = self.client.converse(
                modelId=model.model_id,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": max_tokens},
            )
        except Exception as exc:
            raise ProviderError(type(exc).__name__) from exc
        text = "".join(c.get("text", "") for c in r["output"]["message"]["content"])
        usage = r["usage"]
        return Answer(text, usage["inputTokens"], usage["outputTokens"])

    def embed(self, text: str) -> dict:
        import json

        r = self.client.invoke_model(
            modelId="amazon.titan-embed-text-v2:0",
            body=json.dumps({"inputText": text, "dimensions": 256, "normalize": True}),
        )
        vector = json.loads(r["body"].read())["embedding"]
        return dict(enumerate(vector))
