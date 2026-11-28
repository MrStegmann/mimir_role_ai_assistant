# Quickstart Validation Guide: `001-corpus-rag-qdrant`

**Feature**: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

## Prerequisites

- Python 3.11+ y `uv` instalados.
- Instancias accesibles por URI de **Qdrant** y **MongoDB** configuradas en `.env` (a partir de `.env.example`, sin exponer credenciales reales en control de versiones):
  - `QDRANT_URI`, `QDRANT_API` (si el endpoint requiere autenticación), `QDRANT_COLLECTION`
  - `MONGO_URI`, `MONGODB_DB`
  - `MANUAL_DIR`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_DEVICE`
- Archivos del manual presentes en `docs/manual/` (`.md`, `.txt` y `.csv`).

## 1. Instalar Dependencias con `uv`

```powershell
cd agent
uv sync --dev
```

## 2. Ejecutar Suite de Pruebas Automatizadas

Ejecutar todas las pruebas unitarias e integración (usando `pytest` + `pytest-asyncio` con dobles en memoria sin requerir credenciales externas):

```powershell
cd agent
uv run pytest -v
```

Validaciones cubiertas:
- Segmentación estructural de todos los `.md`, `.txt` y `.csv` reales de `docs/manual/` (0 tablas partidas, 0 filas truncadas).
- Validación del contrato de metadatos (`ChunkPayload`) para el 100% de las unidades y rechazo ante campos vacíos o `tipo` inválido.
- Cliente Qdrant configurado mediante `QDRANT_URI` / `QDRANT_API` (`check_compatibility=False`) e inicialización idempotente de colección e índices de payload (`doc_id`, `tipo`, `categoria`).
- Búsqueda híbrida RRF (densa + dispersa), filtros por metadatos y comportamiento de `RAG_SCORE_THRESHOLD` (lista vacía y trazas estructuradas).
- Sincronización atómica `reindex_document` / `delete_document` entre Qdrant y la colección `documents` en MongoDB (incluyendo estado `error` ante fallo simulado).

## 3. Ingesta Manual del Corpus y Consulta de Prueba (CLI)

1. Inicializar colección e indexar todo `docs/manual/` contra las instancias configuradas en `QDRANT_URI` y `MONGO_URI` (admite tanto `--manual-dir` explícito como resolución automática de `MANUAL_DIR`):
   ```powershell
   cd agent
   uv run python -m dmai_agent.rag.ingest --manual-dir ../docs/manual
   ```
2. Verificar en la colección `documents` de MongoDB (`MONGODB_DB`) que todos los documentos de `docs/manual/` figuran con `status: "indexed"`.
3. Ejecutar una consulta híbrida de prueba por nombre exacto y por concepto:
   ```powershell
   cd agent
   uv run python -m dmai_agent.rag.ingest --query "Bola de fuego" --tipo hechizo
   ```
   Resultado esperado: fragmento completo del hechizo `Bola de fuego` con `score` y sus 5 metadatos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`).
