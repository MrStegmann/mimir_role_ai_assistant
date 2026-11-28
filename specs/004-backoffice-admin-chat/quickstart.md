# Quickstart & Validation Guide: Backoffice Web de Administración y Chat (`004-backoffice-admin-chat`)

**Date**: 2026-11-27 | **Spec**: [spec.md](spec.md) | **Contracts**: [openapi.yaml](contracts/openapi.yaml)

## Prerequisites

1. **Entorno `.env` configurado** en la raíz del repositorio (basado en `.env.example`, sin exponer nunca datos sensibles en documentación ni control de versiones):
   - `MONGO_URI` y `MONGODB_DB` (instancia de MongoDB accesible siempre por URI donde residen `users`, `documents`, `sessions` y `messages`)
   - `QDRANT_URI` y `QDRANT_API` opcional (instancia de Qdrant accesible siempre por URI)
   - `LLM_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct` (modelo ultraligero fijo)
   - `ADMIN_USERNAME` y `ADMIN_PASSWORD_HASH` (hash bcrypt generado con `pwdlib[bcrypt]`, sincronizado en la colección `users` de MongoDB)
   - `JWT_SECRET` (cadena aleatoria segura de al menos 32 caracteres, nunca expuesta en texto plano en specs)
   - `JWT_EXPIRE_MINUTES` (p. ej. `480`) y `COOKIE_SECURE` (`false` en desarrollo HTTP local, `true` en producción HTTPS)
2. **Servicios externos accesibles por URI**: Qdrant (`QDRANT_URI`) y MongoDB (`MONGO_URI`).
3. **Dependencias instaladas**:
   - Backend (`agent/`): `uv sync`
   - Frontend (`backoffice/`): `npm install`

## Scenario 1: Pruebas Automatizadas Backend & Frontend

```powershell
# Desde agent/
uv run pytest tests/unit tests/integration -q

# Desde backoffice/
npm run build
npm test
```

**Expected Outcome**:
- Todas las pruebas unitarias e integración de `pytest` pasan (auth JWT/cookies contra MongoDB `users`, CRUD de manuales `.md`/`.txt`/`.csv` contra MongoDB `documents` y Qdrant, rechazo `409` en duplicados, sesiones/mensajes en MongoDB `sessions`/`messages` y proxy a `AgentWorkflow`).
- `npm run build` y `npm test` completan sin errores de TypeScript, Vite ni Vitest.

## Scenario 2: Arranque Local (Backend + Frontend Dev)

```powershell
# Terminal 1 (desde agent/)
uv run uvicorn dmai_agent.api.app:create_app --factory --host 0.0.0.0 --port 8000

# Terminal 2 (desde backoffice/)
npm run dev
```

1. Abrir `http://localhost:5173/documents` sin haber iniciado sesión.
   - **Expected**: Redirección inmediata (<1 s) a `/login`.
2. Intentar iniciar sesión con contraseña errónea.
   - **Expected**: Respuesta `401`, mensaje de error claro sin revelar detalles internos de las credenciales almacenadas en MongoDB.
3. Iniciar sesión con credenciales válidas sincronizadas en MongoDB `users`.
   - **Expected**: Cookie `HttpOnly` `dmai_admin_session` emitida por el servidor; navegación habilitada a `/documents` y `/chat`.

## Scenario 3: Gestión CRUD de Manuales y Sincronización (US2)

1. En `/documents`, verificar el listado de archivos registrados en MongoDB `documents` con nombre, formato, última modificación, fragmentos y estado (`indexed`).
2. Arrastrar o seleccionar un archivo `.md` o `.txt` nuevo (< 5 MB) y confirmar subida.
   - **Expected**: Archivo guardado en `MANUAL_DIR`, indexado en Qdrant vía `QDRANT_URI` y registrado en MongoDB `documents` como `indexed` con `chunk_count > 0`.
3. Intentar subir el mismo archivo de nuevo o un `.pdf`.
   - **Expected**: El `.pdf` se bloquea en cliente/servidor (`400`); el nombre duplicado se rechaza con `409 Conflict` sin sobrescribir el existente.
4. Abrir el documento en el editor web, modificar texto, alternar vista previa Markdown, intentar salir sin guardar (verificar advertencia) y finalmente pulsar **Guardar y reindexar**.
   - **Expected**: Archivo actualizado, `chunk_count` y `updated_at` actualizados en MongoDB `documents`, cero vectores duplicados en Qdrant.
5. Pulsar **Eliminar** y confirmar en el diálogo modal.
   - **Expected**: Archivo físico, registro en MongoDB `documents` y puntos en Qdrant eliminados por completo.

## Scenario 4: Chat de Pruebas y Barra Lateral de Sesiones (US3)

1. Navegar a `/chat` y pulsar **Nueva sesión** en la barra lateral izquierda.
   - **Expected**: Nueva sesión persistente creada en MongoDB `sessions` y seleccionada en el área principal.
2. Enviar una consulta sobre reglas del manual y luego una consulta fuera de dominio o sin datos suficientes.
   - **Expected**: La consulta válida responde usando el mismo motor LangGraph (`AgentWorkflow` con `Qwen/Qwen2.5-0.5B-Instruct`) y permite desplegar **Fuentes y depuración** (`decision`, `max_score`, fragmentos y puntuaciones); la consulta sin datos devuelve el mensaje fijo de cero invención.
3. Abrir el menú contextual `...` de la sesión, elegir **Renombrar**, probar un título vacío (rechazado) y luego un título válido.
   - **Expected**: Nuevo título persistido en MongoDB `sessions` y visible en la barra lateral.
4. Abrir `...` → **Eliminar** y confirmar.
   - **Expected**: La sesión y todo su historial desaparecen permanentemente de las colecciones `sessions` y `messages` de MongoDB y de la barra lateral.
