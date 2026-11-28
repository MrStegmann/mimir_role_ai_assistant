"""Single-load local Hugging Face model loader with BitsAndBytesConfig and CPU/fp32 fallback."""

from __future__ import annotations

import gc
from dataclasses import dataclass
from typing import Any, Callable

import torch
from loguru import logger
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from dmai_agent.config import Settings


@dataclass
class LoadedModelHandle:
    """Holds references to the loaded model, tokenizer, and active quantization metadata."""

    model_id: str
    quantization_active: str
    device_active: str
    tokenizer: Any
    model: Any
    _closed: bool = False

    @property
    def is_loaded(self) -> bool:
        return not self._closed and self.model is not None and self.tokenizer is not None

    def close(self) -> None:
        """Free model and tokenizer memory and flush CUDA cache if available."""
        if self._closed:
            return
        self._closed = True
        self.model = None
        self.tokenizer = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        logger.info("Recursos del modelo local liberados correctamente", model_id=self.model_id)


def resolve_quantization_and_device(
    quantization: str,
    device: str,
    cuda_available: bool | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """Determine effective quantization mode, target device, and AutoModelForCausalLM kwargs."""
    has_cuda = torch.cuda.is_available() if cuda_available is None else cuda_available
    req_device = device.lower().strip()
    req_quant = quantization.lower().strip()

    use_cuda = has_cuda and req_device in ("auto", "cuda")
    if req_device == "cuda" and not has_cuda:
        logger.warning("LLM_DEVICE='cuda' solicitado pero CUDA no está disponible; aplicando fallback a CPU fp32.")
        use_cuda = False

    if not use_cuda:
        if req_quant in ("4bit", "8bit", "fp16", "bf16"):
            logger.warning(
                f"Cuantización '{req_quant}' solicitada sin GPU CUDA activa; aplicando fallback seguro a CPU fp32."
            )
        return (
            "fp32",
            "cpu",
            {
                "dtype": torch.float32,
                "low_cpu_mem_usage": True,
            },
        )

    # CUDA is active
    effective_quant = "4bit" if req_quant == "auto" else req_quant

    if effective_quant == "4bit":
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        )
        return (
            "4bit",
            "cuda",
            {
                "quantization_config": bnb_config,
                "device_map": "auto",
            },
        )

    if effective_quant == "8bit":
        bnb_config = BitsAndBytesConfig(load_in_8bit=True)
        return (
            "8bit",
            "cuda",
            {
                "quantization_config": bnb_config,
                "device_map": "auto",
            },
        )

    if effective_quant == "bf16":
        return (
            "bf16",
            "cuda",
            {
                "dtype": torch.bfloat16,
                "device_map": "auto",
            },
        )

    if effective_quant == "fp16":
        return (
            "fp16",
            "cuda",
            {
                "dtype": torch.float16,
                "device_map": "auto",
            },
        )

    return (
        "fp32",
        "cuda",
        {
            "dtype": torch.float32,
            "device_map": "auto",
        },
    )


def load_local_model(
    settings: Settings,
    *,
    cuda_available: bool | None = None,
    tokenizer_loader: Callable[..., Any] | None = None,
    model_loader: Callable[..., Any] | None = None,
) -> LoadedModelHandle:
    """Load AutoTokenizer and AutoModelForCausalLM once with fallback to CPU/fp32 on hardware error."""
    tok_fn = tokenizer_loader or AutoTokenizer.from_pretrained
    mod_fn = model_loader or AutoModelForCausalLM.from_pretrained

    quant_active, device_active, model_kwargs = resolve_quantization_and_device(
        settings.llm_quantization,
        settings.llm_device,
        cuda_available=cuda_available,
    )

    logger.info(
        "Iniciando carga única del modelo local",
        model_id=settings.llm_model_id,
        quantization=quant_active,
        device=device_active,
    )

    tokenizer = tok_fn(settings.llm_model_id)
    if getattr(tokenizer, "pad_token", None) is None and getattr(tokenizer, "eos_token", None) is not None:
        tokenizer.pad_token = tokenizer.eos_token

    try:
        model = mod_fn(settings.llm_model_id, **model_kwargs)
    except Exception as exc:
        if device_active == "cuda" or quant_active != "fp32":
            logger.warning(
                f"Fallo al cargar modelo en modo ({quant_active}/{device_active}): {exc}. Reintentando en CPU fp32."
            )
            quant_active = "fp32"
            device_active = "cpu"
            fallback_kwargs = {
                "dtype": torch.float32,
                "low_cpu_mem_usage": True,
            }
            model = mod_fn(settings.llm_model_id, **fallback_kwargs)
        else:
            raise

    return LoadedModelHandle(
        model_id=settings.llm_model_id,
        quantization_active=quant_active,
        device_active=device_active,
        tokenizer=tokenizer,
        model=model,
    )
