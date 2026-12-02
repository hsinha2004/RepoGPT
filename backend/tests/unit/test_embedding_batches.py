"""Memory-bounded embedding batches (a fixed batch of 64 ran the worker out of memory)."""

from __future__ import annotations

import numpy as np
import pytest

from app.services.indexing.embeddings import fastembed_provider as fp


def test_batches_stay_within_the_memory_budget_and_cover_every_text() -> None:
    lengths = [500] * 300 + [2000] * 40 + [5000] * 6 + [10941, 12000]
    batches = fp.plan_batches(lengths, max_batch=32)
    assert sorted(i for b in batches for i in b) == list(range(len(lengths)))
    for batch in batches:
        assert len(batch) <= 32
        longest = max(lengths[i] for i in batch)
        # Either within budget, or a single oversized text on its own.
        assert len(batch) == 1 or len(batch) * longest**2 <= fp.BATCH_CHAR_SQ_BUDGET
    assert any(len(b) == 32 for b in batches)  # short texts still use full batches
    assert fp.plan_batches([], 32) == []


def test_vectors_come_back_in_input_order(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[int]] = []

    class Model:
        def __init__(self, **_: object) -> None:
            pass

        def embed(self, texts: list[str], batch_size: int):
            seen.append([len(t) for t in texts])
            assert batch_size == len(texts)
            return [np.array([float(len(t))]) for t in texts]

    monkeypatch.setattr(fp, "TextEmbedding", Model)
    provider = fp.FastEmbedProvider(model_name="some/model")
    texts = ["x" * n for n in (5900, 10, 5000, 20, 20000)]
    out = provider.embed_documents(texts)
    assert [v[0] for v in out] == [5900, 10, 5000, 20, fp.MAX_EMBED_CHARS]
    assert len(seen) > 1  # long texts were not padded together with short ones
