"""Offline subprocess/cache tests; no Qwen weights or network required."""

import os
import sqlite3
import sys
from contextlib import closing

import numpy as np
import pytest
from app.pipeline import embedder


@pytest.fixture()
def sandbox(monkeypatch, tmp_path):
    model = tmp_path / "local model"
    (model / "1_Pooling").mkdir(parents=True)
    (model / "config.json").write_text('{"model_type":"qwen3","hidden_size":2560}')
    for name in (
        "modules.json",
        "tokenizer.json",
        "config_sentence_transformers.json",
        "model.safetensors",
        "1_Pooling/config.json",
    ):
        (model / name).write_text("{}")
    worker = tmp_path / "probe.py"
    worker.write_text("""
import base64, json, os, struct, sys
assert os.environ["HF_HUB_OFFLINE"] == "1"
assert "OPENAI_API_KEY" not in os.environ
for line in sys.stdin:
    req = json.loads(line)
    batch = bytearray()
    for text in req["texts"]:
        row = [0.0] * 2560
        row[0 if req["query"] else len(text)] = 2.0
        batch.extend(struct.pack("<2560f", *row))
    print(base64.b64encode(batch).decode(), flush=True)
""")
    monkeypatch.setattr(embedder, "_WORKER", worker)
    monkeypatch.setenv("CONTEXTAI_EMBED_PYTHON", sys.executable)
    monkeypatch.setenv("CONTEXTAI_EMBED_MODEL", str(model))
    monkeypatch.setenv("OPENAI_API_KEY", "never-forward")
    with closing(embedder.Embedder(cache_dir=tmp_path)) as client:
        yield client


def test_optional_missing_model(monkeypatch, tmp_path):
    monkeypatch.setenv("CONTEXTAI_EMBED_MODEL", str(tmp_path / "absent"))
    client = embedder.Embedder(cache_dir=tmp_path)
    assert not client.available
    with pytest.raises(RuntimeError, match="Qwen3-Embedding"):
        client.embed_query("hello")


def test_order_batching_and_private_disk_cache(sandbox, tmp_path):
    assert sandbox.available and sandbox.name == "Qwen3-Embedding-4B"
    assert sandbox.embed([]).shape == (0, 2560)
    private = "example upload 我的文档"
    texts = [private, "a", private] + ["z" * i for i in range(2, 13)]
    docs = sandbox.embed(texts)
    query = sandbox.embed_query(private)
    assert docs.shape == (len(texts), 2560) and query.shape == (2560,)
    assert docs.argmax(axis=1).tolist() == [len(t) for t in texts]
    assert query.argmax() == 0
    np.testing.assert_allclose(np.linalg.norm(docs, axis=1), 1.0)
    assert private.encode() not in sandbox._db.read_bytes()
    if os.name == "posix":
        assert sandbox._db.stat().st_mode & 0o077 == 0
    sandbox.close()
    with closing(embedder.Embedder(cache_dir=tmp_path)) as other:
        np.testing.assert_array_equal(other.embed(texts), docs)
        np.testing.assert_array_equal(other.embed_query(private), query)
        assert other._process is None
        other.clear_cache()
        assert not other._db.exists()


def test_cache_invalidated_on_model_change(sandbox, tmp_path):
    sandbox.embed(["test"])
    (sandbox._model / "model.safetensors").write_text("new weights")
    with closing(embedder.Embedder(cache_dir=tmp_path)) as updated:
        updated.embed(["test"])
        assert updated._process is not None


def test_corrupt_cache_row_is_recomputed(sandbox):
    expected = sandbox.embed(["test"])
    with closing(sqlite3.connect(sandbox._db)) as db, db:
        db.execute("UPDATE vectors SET data=zeroblob(10240)")
    np.testing.assert_array_equal(sandbox.embed(["test"]), expected)


@pytest.mark.parametrize(
    "body", ["import time; time.sleep(10)", "print('invalid base64')"]
)
def test_failed_workers_are_reaped_and_can_restart(sandbox, body):
    worker = embedder._WORKER
    good = worker.read_text()
    worker.write_text(body)
    sandbox._timeout = 0.25
    with pytest.raises(RuntimeError):
        sandbox.embed(["test"])
    assert sandbox._process is None
    worker.write_text(good)
    sandbox._timeout = 3
    assert sandbox.embed(["test"]).shape == (1, 2560)
