# Implementation Plan: Preparación del Corpus e Infraestructura de Búsqueda Híbrida

**Branch**: `001-corpus-rag-qdrant` | **Date**: 2026-12-17 | **Spec**: [spec.md](file:///d:/Github/DMAI/specs/001-corpus-rag-qdrant/spec.md)
**Input**: Feature specification from `/specs/001-corpus-rag-qdrant/spec.md`

## Summary

Implementar el pipeline de preparación estructural del corpus (`docs/manual/*.md`, `*.txt` y `*.csv`), validación estricta del contrato de metadatos (`doc_id`, `tipo`, `categoria`, `nivel_rango`, `fuente`), inicialización idempotente de **Qdrant conectado siempre por URI** (`QDRANT_URI` y credencial opcional `QDRANT_API`) con vectores densos y dispersos (`BAAI/bge-m3`), búsqueda híbrida con fusión RRF y filtros opcionales, y sincronización atómica por `doc_id` entre Qdrant y la colección `documents` en **MongoDB conectado siempre por URI** (`MONGO_URI` y `MONGODB_DB`, eliminando cualquier uso de TinyDB).

## Technical Context

**Language/Version**: Python 3.11+ (gestión de entorno y paquetes con `uv`)
**Primary Dependencies**: `markdown-it-py`, `pydantic` (v2), `pydantic-settings`, `qdrant-client`, `motor`, `pymongo`, `torch`, `transformers`, `loguru`
**Storage**: Qdrant siempre a través de URI (`QDRANT_URI` + `QDRANT_API` opcional para vectores densos/dispersos y payload) + MongoDB siempre a través de URI (`MONGO_URI` + `MONGODB_DB` vía `motor` para la colección `documents`, sin TinyDB)
**Testing**: `pytest` + `pytest-asyncio`
**Target Platform**: Linux container (Docker Compose `api-agent`) / Windows desarrollo local
**Project Type**: Backend service module (`agent/`) conectado por URI a Qdrant y MongoDB
**Performance Goals**: Ingesta completa de `docs/manual/` (~34 archivos) sin desbordamiento de memoria; consultas híbridas sub-segundo tras carga del modelo local de embeddings
**Constraints**: Embeddings 100% locales sin APIs externas; Qdrant y MongoDB consumidos exclusivamente vía URI (sin contenedores locales obligatorios ni TinyDB); 0 tablas o bloques de estadísticas partidos; cero exposición de credenciales o URIs privadas en documentación; trazabilidad estructurada de `score` con `loguru`
**Scale/Scope**: Corpus actual de ~34 archivos en `docs/manual/` (Markdown, texto y CSV), extensible mediante reindexación/borrado por `doc_id`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Cero Invención y RAG Obligatorio (Tool-First)**: PASS — Este sprint sienta las bases obligatorias: chunking estructural con `markdown-it-py` preservando unidades completas (incluyendo cohesión de subsecciones `###` bajo su sección padre `##` hasta `CHUNK_MAX_CHARS`), cinco metadatos obligatorios en payload y `RAG_SCORE_THRESHOLD` estricto en el retriever contra Qdrant vía URI (devolviendo `[]` si ningún fragmento califica).
- **II. Rol Único de Jugador y Aislamiento de Accesos**: PASS — Todo el contenido de `docs/manual/` se indexa de forma uniforme sin exclusiones ni distinciones entre jugador y Máster (FR-005).
- **III. Backoffice Ligero y Autenticación Persistida en MongoDB**: N/A (fuera de alcance del Sprint 1; `CorpusSyncService` y `DocumentRegistry` sobre MongoDB proveen las operaciones que consume `/admin/documents/*`).
- **IV. Inferencia Ultraligera Fija y Persistencia Unificada por URI**: PASS — Embeddings locales con `BAAI/bge-m3` sobre PyTorch + `transformers`; Qdrant consumido siempre vía `QDRANT_URI`; registro de documentos persistido en la colección `documents` de MongoDB vía `MONGO_URI` (`motor`), sin TinyDB.
- **V. Contratos Tipados, Confidencialidad Documental y Calidad Verificable**: PASS — Esquemas Pydantic v2, configuración por `pydantic-settings` (`.env`) sin secretos expuestos en `specs/`, logging estructurado con `loguru` incluyendo *scores* de recuperación, y pruebas en `pytest` + `pytest-asyncio`.
- **Post-Design Re-check**: PASS — El diseño en `data-model.md` y `contracts/rag-corpus-contracts.md` respeta todos los principios y el stack aprobado en la Constitución v2.0.0 (`uv`, `qdrant-client` por URI, `motor` por URI, `pydantic-settings`, `loguru`).

## Project Structure

### Documentation (this feature)

```text
specs/001-corpus-rag-qdrant/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── rag-corpus-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks command)
```

### Source Code (repository root)

```text
docker-compose.yml
.env.example

agent/
├── pyproject.toml
├── src/
│   └── dmai_agent/
│       ├── __init__.py
│       ├── config.py
│       └── rag/
│           ├── __init__.py
│           ├── schemas.py
│           ├── metadata.py
│           ├── chunkers.py
│           ├── embeddings.py
│           ├── qdrant_store.py
│           ├── retriever.py
│           ├── document_registry.py
│           ├── sync_service.py
│           └── ingest.py
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_chunkers_markdown.py
    │   ├── test_chunkers_csv.py
    │   ├── test_payload_validation.py
    │   ├── test_sync_service.py
    │   └── test_ingest_cli.py
    └── integration/
        ├── test_qdrant_collection.py
        └── test_hybrid_retriever.py
```

**Structure Decision**: Se adopta el directorio `agent/` en la raíz del repositorio como paquete Python gestionado con `uv` (`dmai_agent`), separando el módulo `rag/` para preparación del corpus, colección Qdrant conectada por `QDRANT_URI`, retriever híbrido y sincronización con la colección `documents` de MongoDB conectada por `MONGO_URI`.

## Complexity Tracking

No hay violaciones a la Constitución que requieran justificación.
