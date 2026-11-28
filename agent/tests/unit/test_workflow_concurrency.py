"""Unit tests for AgentWorkflow concurrency with InferenceGate: >=20 simultaneous queries and queue timeout system_busy (T008)."""

from __future__ import annotations

import asyncio

from dmai_agent.concurrency.inference_gate import InferenceGate
from dmai_agent.graph.workflow import SYSTEM_BUSY_MESSAGE, AgentWorkflow
from dmai_agent.rag.schemas import SearchResult
from tests.conftest import FakeHybridRetriever


class ConcurrencyMeasuringLLMClient:
    """Fake LLM client without internal lock so InferenceGate concurrency can be measured directly."""

    def __init__(self, delay_seconds: float = 0.01) -> None:
        self.delay_seconds = delay_seconds
        self.active = 0
        self.max_active = 0
        self.call_count = 0
        self.model_id = "Qwen/Qwen2.5-0.5B-Instruct"
        self.quantization_active = "fp32"

    @property
    def is_loaded(self) -> bool:
        return True

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.active += 1
        if self.active > self.max_active:
            self.max_active = self.active
        self.call_count += 1
        try:
            await asyncio.sleep(self.delay_seconds)
            return "La iniciativa se calcula lanzando 1d10 más Agilidad."
        finally:
            self.active -= 1

    def close(self) -> None:
        pass


async def test_workflow_20_simultaneous_queries_respect_gate_limit(
    sample_search_results: list[SearchResult],
) -> None:
    """Burst of 20 simultaneous queries through AgentWorkflow completes 100% with max concurrency == gate limit (SC-001)."""
    retriever = FakeHybridRetriever(results=sample_search_results)
    llm_client = ConcurrencyMeasuringLLMClient(delay_seconds=0.005)
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=5.0)

    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=None,
        inference_gate=gate,
    )

    states = await asyncio.gather(
        *(
            workflow.ainvoke(
                session_key=f"discord:dm:{1000 + i}",
                query="¿Cómo se determina la iniciativa en combate?",
            )
            for i in range(20)
        )
    )

    assert len(states) == 20
    assert all(s["decision"] == "llm_generated" for s in states)
    assert all(s["llm_invoked"] is True for s in states)
    assert llm_client.call_count == 20
    assert llm_client.max_active == 1


async def test_workflow_returns_system_busy_when_inference_queue_times_out(
    sample_search_results: list[SearchResult],
) -> None:
    """When queue wait exceeds queue_timeout_seconds, workflow returns decision='system_busy', fixed message, and llm_invoked=False."""
    retriever = FakeHybridRetriever(results=sample_search_results)
    llm_client = ConcurrencyMeasuringLLMClient(delay_seconds=0.2)
    gate = InferenceGate(max_concurrency=1, queue_timeout_seconds=0.03)

    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=None,
        inference_gate=gate,
    )

    first, second = await asyncio.gather(
        workflow.ainvoke(
            session_key="discord:dm:1",
            query="¿Cómo funciona la iniciativa?",
        ),
        workflow.ainvoke(
            session_key="admin:test-session",
            query="¿Cómo funciona la iniciativa?",
        ),
    )

    decisions = {first["decision"], second["decision"]}
    assert decisions == {"llm_generated", "system_busy"}

    busy_state = second if second["decision"] == "system_busy" else first
    assert busy_state["decision"] == "system_busy"
    assert busy_state["llm_invoked"] is False
    assert busy_state["response"] == SYSTEM_BUSY_MESSAGE
    assert llm_client.call_count == 1
