"""Local hybrid embeddings provider (dense + lexical sparse) using PyTorch + Hugging Face transformers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence, runtime_checkable

import torch
import torch.nn.functional as F
from loguru import logger
from transformers import AutoModel, AutoTokenizer


@dataclass(frozen=True)
class HybridEmbedding:
    """Pair of 1024-d L2-normalized dense vector and sparse lexical weights."""

    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for generating dense + sparse hybrid embeddings."""

    def embed_documents(self, texts: Sequence[str]) -> list[HybridEmbedding]: ...

    def embed_query(self, text: str) -> HybridEmbedding: ...


class BgeM3EmbeddingProvider:
    """Local BAAI/bge-m3 provider producing dense (1024-d L2) and lexical sparse vectors on PyTorch."""

    def __init__(
        self,
        model_name: str,
        device: str,
        max_length: int = 1024,
        batch_size: int = 16,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self.batch_size = batch_size
        self._tokenizer = None
        self._model = None
        self._special_token_ids: set[int] = set()

    def warmup(self) -> None:
        """Preload tokenizer and embedding model into memory during service startup."""
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return
        logger.info(
            "Cargando modelo local de embeddings híbridos",
            model_name=self.model_name,
            device=self.device,
        )
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModel.from_pretrained(self.model_name)
        self._model.to(self.device)
        self._model.eval()
        self._special_token_ids = set(getattr(self._tokenizer, "all_special_ids", []) or [])

    @torch.no_grad()
    def _encode_batch(self, texts: Sequence[str]) -> list[HybridEmbedding]:
        self._ensure_loaded()
        assert self._tokenizer is not None and self._model is not None

        encoded = self._tokenizer(
            list(texts),
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        ).to(self.device)

        outputs = self._model(**encoded)
        last_hidden = outputs.last_hidden_state  # (B, L, H)

        # BAAI/bge-m3 uses CLS pooling (index 0) followed by L2 normalization
        cls_embeddings = F.normalize(last_hidden[:, 0], p=2, dim=-1)  # (B, H)
        token_norms = torch.norm(last_hidden, p=2, dim=-1)  # (B, L)

        input_ids_list = encoded["input_ids"].detach().cpu().tolist()
        attn_mask_list = encoded["attention_mask"].detach().cpu().tolist()
        dense_list = cls_embeddings.detach().cpu().tolist()
        norms_list = token_norms.detach().cpu().tolist()

        results: list[HybridEmbedding] = []
        for b_idx in range(len(texts)):
            token_weights: dict[int, float] = {}
            for tok_id, mask_val, weight in zip(
                input_ids_list[b_idx],
                attn_mask_list[b_idx],
                norms_list[b_idx],
            ):
                if not mask_val or tok_id in self._special_token_ids:
                    continue
                w = float(weight)
                if w > token_weights.get(int(tok_id), 0.0):
                    token_weights[int(tok_id)] = w

            sorted_sparse = sorted(token_weights.items(), key=lambda item: item[0])
            sparse_indices = [k for k, _ in sorted_sparse]
            sparse_values = [v for _, v in sorted_sparse]

            results.append(
                HybridEmbedding(
                    dense=[float(x) for x in dense_list[b_idx]],
                    sparse_indices=sparse_indices,
                    sparse_values=sparse_values,
                )
            )

        return results

    def embed_documents(self, texts: Sequence[str]) -> list[HybridEmbedding]:
        """Compute hybrid embeddings for a sequence of document chunks in batches."""
        if not texts:
            return []
        all_embeddings: list[HybridEmbedding] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            all_embeddings.extend(self._encode_batch(batch))
        return all_embeddings

    def embed_query(self, text: str) -> HybridEmbedding:
        """Compute hybrid embedding for a single user search query."""
        return self._encode_batch([text])[0]
