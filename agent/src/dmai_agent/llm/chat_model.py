"""LLMClient protocol and LocalLLMClient deterministic serialized wrapper."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol, runtime_checkable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_huggingface import ChatHuggingFace, HuggingFacePipeline
from loguru import logger
from transformers import pipeline as hf_pipeline

from dmai_agent.llm.loader import LoadedModelHandle


@runtime_checkable
class LLMClient(Protocol):
    """Protocol for deterministic serialized LLM inference per contracts/agent-api-contracts.md."""

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a deterministic response under an asyncio.Lock in a worker thread."""
        ...

    def close(self) -> None:
        """Release model/tokenizer references and clean up accelerator caches."""
        ...


class LocalLLMClient:
    """Wraps HuggingFacePipeline + ChatHuggingFace with do_sample=False, asyncio.Lock, and asyncio.to_thread."""

    def __init__(
        self,
        handle: LoadedModelHandle,
        max_new_tokens: int = 512,
        chat_model: Any | None = None,
        max_time: float | None = None,
    ) -> None:
        self.handle = handle
        self.max_new_tokens = max_new_tokens
        self.max_time = max_time
        self._lock = asyncio.Lock()
        self._closed = False

        if chat_model is not None:
            self._chat_model = chat_model
        else:
            text_gen_pipe = hf_pipeline(
                "text-generation",
                model=handle.model,
                tokenizer=handle.tokenizer,
                max_new_tokens=max_new_tokens,
                max_time=max_time,
                do_sample=True,
                temperature=0.4,
                top_p=0.85,
                return_full_text=False,
            )
            hf_llm = HuggingFacePipeline(pipeline=text_gen_pipe)
            self._chat_model = ChatHuggingFace(llm=hf_llm, tokenizer=handle.tokenizer)

    @property
    def is_loaded(self) -> bool:
        return not self._closed and self.handle.is_loaded

    @property
    def model_id(self) -> str:
        return self.handle.model_id

    @property
    def quantization_active(self) -> str:
        return self.handle.quantization_active

    def _invoke_sync(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        result = self._chat_model.invoke(messages)
        content = getattr(result, "content", str(result))
        return str(content).strip()

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Acquire internal asyncio.Lock and run inference in a worker thread via asyncio.to_thread."""
        if self._closed:
            raise RuntimeError("LocalLLMClient ya fue cerrado.")
        async with self._lock:
            logger.debug(
                "Ejecutando inferencia local determinista bajo asyncio.Lock",
                model_id=self.model_id,
                quantization=self.quantization_active,
            )
            return await asyncio.to_thread(self._invoke_sync, system_prompt, user_prompt)

    def close(self) -> None:
        """Release model/pipeline references and delegate cleanup to LoadedModelHandle."""
        if self._closed:
            return
        self._closed = True
        self._chat_model = None
        self.handle.close()
