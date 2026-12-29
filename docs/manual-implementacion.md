# Manual de implementación

## Fase 1: en local, sin costo

Requisitos: Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
cp .env.example .env               # reemplazar las claves CAMBIAR
uvicorn gateway.app:create_app --factory --env-file .env
```

Abrir http://127.0.0.1:8000, escribir las claves en el panel y probar.

## Comportamiento
- **Presupuesto:** se reserva el costo máximo antes de llamar al modelo y se ajusta con el consumo real.
- **Caché:** separada por equipo. En local compara palabras; con Bedrock usa embeddings de Titan.
- **Modelos:** las preguntas largas o de análisis van al modelo capaz; el resto, al económico.
- **Respaldo:** si un modelo falla se usa el otro; tras tres fallos seguidos se deja de llamar durante 30 segundos.

## Límites actuales
El gasto, la caché, las métricas y el simulacro viven en memoria: se pierden al reiniciar y solo sirven con una réplica. Antes de usar varias réplicas en EKS pasan a DynamoDB y S3 Vectors.
