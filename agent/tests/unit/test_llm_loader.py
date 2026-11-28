"""Unit tests for local LLM quantization resolution, CPU/fp32 fallback, and resource cleanup (US4)."""

from __future__ import annotations

from typing import Any

import torch

from dmai_agent.config import Settings
from dmai_agent.llm.chat_model import LocalLLMClient
from dmai_agent.llm.loader import load_local_model, resolve_quantization_and_device


class DummyTokenizer:
    def __init__(self) -> None:
        self.pad_token: str | None = None
        self.eos_token: str = "<eos>"


class DummyModel:
    def __init__(self, kwargs: dict[str, Any]) -> None:
        self.kwargs = kwargs


def test_resolve_quantization_4bit_and_8bit_when_cuda_available() -> None:
    quant4, dev4, kwargs4 = resolve_quantization_and_device("4bit", "auto", cuda_available=True)
    assert quant4 == "4bit"
    assert dev4 == "cuda"
    assert "quantization_config" in kwargs4
    assert kwargs4["quantization_config"].load_in_4bit is True
    assert kwargs4["device_map"] == "auto"

    quant8, dev8, kwargs8 = resolve_quantization_and_device("8bit", "cuda", cuda_available=True)
    assert quant8 == "8bit"
    assert dev8 == "cuda"
    assert kwargs8["quantization_config"].load_in_8bit is True


def test_resolve_quantization_cpu_fp32_fallback_when_cuda_unavailable() -> None:
    quant, dev, kwargs = resolve_quantization_and_device("4bit", "auto", cuda_available=False)
    assert quant == "fp32"
    assert dev == "cpu"
    assert kwargs["dtype"] == torch.float32
    assert "torch_dtype" not in kwargs
    assert "quantization_config" not in kwargs


def test_resolve_quantization_bf16_fp16_fp32_when_cuda_available() -> None:
    quant_bf16, dev_bf16, kwargs_bf16 = resolve_quantization_and_device("bf16", "cuda", cuda_available=True)
    assert quant_bf16 == "bf16"
    assert dev_bf16 == "cuda"
    assert kwargs_bf16["dtype"] == torch.bfloat16
    assert "torch_dtype" not in kwargs_bf16

    quant_fp16, dev_fp16, kwargs_fp16 = resolve_quantization_and_device("fp16", "cuda", cuda_available=True)
    assert quant_fp16 == "fp16"
    assert dev_fp16 == "cuda"
    assert kwargs_fp16["dtype"] == torch.float16
    assert "torch_dtype" not in kwargs_fp16

    quant_fp32, dev_fp32, kwargs_fp32 = resolve_quantization_and_device("fp32", "cuda", cuda_available=True)
    assert quant_fp32 == "fp32"
    assert dev_fp32 == "cuda"
    assert kwargs_fp32["dtype"] == torch.float32
    assert "torch_dtype" not in kwargs_fp32


def test_load_local_model_fallback_on_loader_exception_and_cleanup() -> None:
    settings = Settings(
        qdrant_uri="http://localhost:6333",
        mongo_uri="mongodb://localhost:27017",
        llm_model_id="Qwen/Qwen2.5-0.5B-Instruct",
        llm_quantization="4bit",
        llm_device="cuda",
    )
    attempts: list[dict[str, Any]] = []

    def fake_model_loader(model_id: str, **kwargs: Any) -> DummyModel:
        attempts.append({"model_id": model_id, **kwargs})
        if len(attempts) == 1:
            raise RuntimeError("Simulated bitsandbytes CUDA error")
        return DummyModel(kwargs)

    handle = load_local_model(
        settings,
        cuda_available=True,
        tokenizer_loader=lambda _: DummyTokenizer(),
        model_loader=fake_model_loader,
    )

    assert len(attempts) == 2
    assert attempts[1]["dtype"] == torch.float32
    assert "torch_dtype" not in attempts[1]
    assert handle.quantization_active == "fp32"
    assert handle.device_active == "cpu"
    assert handle.is_loaded is True
    assert handle.tokenizer.pad_token == "<eos>"

    # Verify LocalLLMClient close releases references
    class FakeChatModel:
        def invoke(self, messages: Any) -> Any:
            return type("Msg", (), {"content": "Respuesta determinista"})()

    client = LocalLLMClient(handle=handle, max_new_tokens=128, chat_model=FakeChatModel())
    assert client.is_loaded is True
    client.close()
    assert client.is_loaded is False
    assert handle.is_loaded is False
    assert handle.model is None
    assert handle.tokenizer is None
