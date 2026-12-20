"""Protected /admin/sessions/* endpoints for Backoffice test chat and MongoDB session persistence."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from dmai_agent.api.admin_auth import get_current_admin
from dmai_agent.api.schemas import (
    AdminChatMessage,
    AdminChatRequest,
    AdminChatResponse,
    AdminSession,
    ChatDebugMetadata,
    CreateSessionRequest,
    RenameSessionRequest,
    RetrievedChunkDebug,
)

router = APIRouter(
    prefix="/admin/sessions",
    tags=["admin-chat"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("", response_model=list[AdminSession])
async def list_sessions(request: Request) -> list[AdminSession]:
    """List all Backoffice chat sessions ordered by updated_at descending."""
    runtime = request.app.state.runtime
    return await runtime.admin_store.list_sessions()


@router.post("", response_model=AdminSession, status_code=status.HTTP_201_CREATED)
async def create_session(
    request: Request,
    payload: CreateSessionRequest | None = None,
) -> AdminSession:
    """Create a new persistent Backoffice chat session."""
    runtime = request.app.state.runtime
    title = payload.title if payload is not None else None
    return await runtime.admin_store.create_session(title=title)


@router.patch("/{session_id}", response_model=AdminSession)
async def rename_session(
    session_id: str,
    payload: RenameSessionRequest,
    request: Request,
) -> AdminSession:
    """Rename an existing Backoffice chat session."""
    runtime = request.app.state.runtime
    updated = await runtime.admin_store.rename_session(session_id=session_id, title=payload.title)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sesión '{session_id}' no encontrada.",
        )
    return updated


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: str, request: Request) -> Response:
    """Delete a Backoffice chat session and all its messages."""
    runtime = request.app.state.runtime
    deleted = await runtime.admin_store.delete_session(session_id=session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sesión '{session_id}' no encontrada.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{session_id}/messages", response_model=list[AdminChatMessage])
async def list_session_messages(session_id: str, request: Request) -> list[AdminChatMessage]:
    """Return ordered message history for a Backoffice chat session."""
    runtime = request.app.state.runtime
    session = await runtime.admin_store.get_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sesión '{session_id}' no encontrada.",
        )
    return await runtime.admin_store.list_messages(session_id)


@router.post("/{session_id}/chat", response_model=AdminChatResponse)
async def post_session_chat(
    session_id: str,
    payload: AdminChatRequest,
    request: Request,
) -> AdminChatResponse:
    """Execute a test query through AgentWorkflow with zero-invention guardrails and persist exchange."""
    runtime = request.app.state.runtime
    session = await runtime.admin_store.get_session(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sesión '{session_id}' no encontrada.",
        )

    state = await runtime.workflow.ainvoke(
        session_key=f"admin:{session_id}",
        query=payload.query,
    )

    retrieved_docs = state.get("retrieved_docs") or []
    retrieved_chunks = [
        RetrievedChunkDebug(
            chunk_id=doc.chunk_id,
            fuente=doc.payload.fuente,
            score=float(doc.score),
            text=doc.text,
        )
        for doc in retrieved_docs
    ]
    debug = ChatDebugMetadata(
        intent=str(state.get("intent", "rules_query")),
        decision=str(state.get("decision", "no_data_cutoff")),
        llm_invoked=bool(state.get("llm_invoked", False)),
        max_score=state.get("max_score"),
        sources=list(state.get("sources", [])),
        retrieved_chunks=retrieved_chunks,
        latency_ms=state.get("latency_ms"),
        queue_wait_ms=state.get("queue_wait_ms"),
        generation_ms=state.get("generation_ms"),
        retrieval_scores=list(state.get("retrieval_scores") or state.get("evaluated_scores") or []),
        guardrail_triggered=bool(state.get("guardrail_triggered", False)),
        generation_timeout_budget_ms=state.get("generation_timeout_budget_ms"),
        queue_timeout_budget_ms=state.get("queue_timeout_budget_ms"),
        generation_timeout_ratio=state.get("generation_timeout_ratio"),
        queue_timeout_ratio=state.get("queue_timeout_ratio"),
        timeout_risk=state.get("timeout_risk") or "ok",
        failure_type=state.get("failure_type"),
        guardrail_layer=state.get("guardrail_layer"),
        guardrail_reason=state.get("guardrail_reason"),
    )

    exchange = await runtime.admin_store.append_exchange(
        session_id=session_id,
        user_content=payload.query,
        assistant_content=state.get("response", ""),
        debug=debug,
    )
    if exchange is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sesión '{session_id}' no encontrada.",
        )

    updated_session, user_msg, assistant_msg = exchange
    return AdminChatResponse(
        session=updated_session,
        user_message=user_msg,
        assistant_message=assistant_msg,
    )
