import numpy as np
import pytest

from badil.embedding import cache


def fake_embed(texts):
    return [[float(len(t)), 1.0] for t in texts]


def test_resumes_after_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "BATCH_SIZE", 2)
    calls = []

    def flaky(texts):
        calls.append(list(texts))
        if len(calls) == 2:
            raise KeyboardInterrupt
        return fake_embed(texts)

    monkeypatch.setattr(cache, "embed", flaky)
    texts = ["a", "bb", "ccc", "dddd", "eeeee"]
    with pytest.raises(KeyboardInterrupt):
        cache.embed_cached(texts, tmp_path)
    assert len(list(tmp_path.glob("shard_*.npz"))) == 1

    calls.clear()
    monkeypatch.setattr(cache, "embed", lambda t: calls.append(list(t)) or fake_embed(t))
    vectors = cache.embed_cached(texts, tmp_path)
    assert calls == [["ccc", "dddd"], ["eeeee"]]
    assert vectors[:, 0].tolist() == [1, 2, 3, 4, 5]


def test_known_vectors_are_not_embedded(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "embed", lambda t: pytest.fail("should not embed"))
    vectors = cache.embed_cached(["x"], tmp_path, {"x": [9.0, 9.0]})
    assert np.allclose(vectors, [[9.0, 9.0]])
