"""Local Qwen3 embeddings with an isolated, lazy worker and disk cache."""

from __future__ import annotations

import atexit
import base64
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from functools import cache
from pathlib import Path

import numpy as np

_RUNTIME = Path(__file__).resolve().parents[3] / ".runtime"
_WORKER = Path(__file__).with_name("embedding_worker.py")
_BATCH = 8


def _interpreter() -> Path:
    configured = os.getenv("CONTEXTAI_EMBED_PYTHON")
    if configured:
        return Path(configured).expanduser().absolute()
    shortcut = _RUNTIME / "qwen-python"
    # Follow the optional shortcut exactly once. Resolving a venv's bin/python
    # all the way to the base interpreter would lose its site-packages.
    if shortcut.is_symlink():
        return shortcut.parent / shortcut.readlink()
    return Path(sys.executable)


class Embedder:
    """One process per app, serialising access to the shared GPU context."""

    def __init__(self, cache_dir: Path = _RUNTIME, timeout: float = 60):
        self._model = (
            Path(os.getenv("CONTEXTAI_EMBED_MODEL", _RUNTIME / "qwen-embedding"))
            .expanduser()
            .absolute()
        )
        self._python = _interpreter()
        self._device = os.getenv("CONTEXTAI_EMBED_DEVICE", "auto")
        self._timeout = timeout
        self._db = cache_dir / "embeddings.sqlite3"
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self.dimension = 0
        self.name = "Qwen3-Embedding"
        self.available = False
        try:
            config = json.loads((self._model / "config.json").read_text())
            dim = int(config["hidden_size"])
            if config.get("model_type") != "qwen3" or dim not in (1024, 2560, 4096):
                return
            if not os.access(self._python, os.X_OK):
                return
            index = self._model / "model.safetensors.index.json"
            shards = (
                set(json.loads(index.read_text())["weight_map"].values())
                if index.is_file()
                else {"model.safetensors"}
            )
            if not shards or any(
                Path(name).name != name or not name.endswith(".safetensors")
                for name in shards
            ):
                return
            files = sorted(
                shards
                | {
                    "config.json",
                    "modules.json",
                    "config_sentence_transformers.json",
                    "tokenizer.json",
                    "1_Pooling/config.json",
                }
            )
            # Fingerprint shard/metadata changes without reading gigabytes on startup.
            fingerprint = hashlib.sha256(b"qwen3-query-prompt-v1/1024")
            for name in files:
                stat = (self._model / name).stat()
                if not stat.st_size:
                    return
                fingerprint.update(f"{name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
            self._prefix = fingerprint.digest()
            self.dimension = dim
            self.name += "-" + {1024: "0.6B", 2560: "4B", 4096: "8B"}[dim]
            self.available = True
        except (KeyError, TypeError, AttributeError, ValueError, OSError):
            # Optional model assets are absent or incomplete. Keyword search remains usable.
            return

    def _spawn(self):
        env = {
            k: os.environ[k]
            for k in (
                "HOME",
                "PATH",
                "TMPDIR",
                "TEMP",
                "SYSTEMROOT",
                "CUDA_VISIBLE_DEVICES",
            )
            if k in os.environ
        }
        env.update(
            HF_HUB_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            HF_HUB_DISABLE_PROGRESS_BARS="1",
            TOKENIZERS_PARALLELISM="false",
        )
        return subprocess.Popen(
            [
                str(self._python),
                "-I",
                "-B",
                "-u",
                str(_WORKER),
                str(self._model),
                self._device,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
        )

    def _infer(self, texts: list[str], query: bool) -> np.ndarray:
        if self._process is None or self._process.poll() is not None:
            self._shutdown()
            self._process = self._spawn()
        process = self._process
        timer = threading.Timer(self._timeout, process.kill)
        timer.daemon = True
        timer.start()
        try:
            message = json.dumps({"texts": texts, "query": query}, ensure_ascii=False)
            process.stdin.write(message.encode() + b"\n")
            process.stdin.flush()
            reply = process.stdout.readline(2 * len(texts) * self.dimension * 4 + 2)
            if not reply.endswith(b"\n"):
                raise ValueError("Embedding worker stopped")
            packed = base64.b64decode(reply[:-1], validate=True)
            vectors = np.frombuffer(packed, dtype="<f4").reshape(
                len(texts), self.dimension
            )
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms <= 0).any():
                raise ValueError("Invalid embeddings")
            return vectors / norms
        except (OSError, ValueError) as exc:
            self._shutdown()
            raise RuntimeError(
                "本地向量模型超时或推理失败，请检查模型、设备和 Python 环境。"
            ) from exc
        finally:
            timer.cancel()

    def _encode(self, texts: list[str], query: bool) -> np.ndarray:
        if not self.available:
            raise RuntimeError("请先配置本地 Qwen3-Embedding 模型。")
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        namespace = self._prefix + (b"q" if query else b"d")
        keys = [hashlib.sha256(namespace + text.encode()).digest() for text in texts]
        unique = dict(zip(keys, texts))
        cached = {}
        try:
            with self._lock:
                self._db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                if not self._db.exists():
                    self._db.touch(mode=0o600)
                with closing(sqlite3.connect(self._db)) as db:
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS vectors (key BLOB PRIMARY KEY, data BLOB NOT NULL)"
                    )
                    for key in unique:
                        row = db.execute(
                            "SELECT data FROM vectors WHERE key=?", (key,)
                        ).fetchone()
                        if row and len(row[0]) == self.dimension * 4:
                            vector = np.frombuffer(row[0], dtype="<f4")
                            if abs(np.linalg.norm(vector) - 1) < 1e-4:
                                cached[key] = vector
                    missing = [key for key in unique if key not in cached]
                    for i in range(0, len(missing), _BATCH):
                        batch = missing[i : i + _BATCH]
                        vectors = self._infer([unique[key] for key in batch], query)
                        cached.update(zip(batch, vectors))
                        # Commit each batch promptly, never hold a DB write lock during inference.
                        with db:
                            db.executemany(
                                "INSERT OR REPLACE INTO vectors VALUES (?,?)",
                                [(k, cached[k].astype("<f4").tobytes()) for k in batch],
                            )
                    if missing:
                        with db:
                            db.execute(
                                "DELETE FROM vectors WHERE rowid <= (SELECT MAX(rowid) - 10000 FROM vectors)"
                            )
        except (OSError, sqlite3.Error) as exc:
            raise RuntimeError("无法启动本地向量服务或读写缓存。") from exc
        return np.stack([cached[key] for key in keys])

    def embed(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts, False)

    def embed_query(self, text: str) -> np.ndarray:
        return self._encode([text], True)[0]

    def clear_cache(self) -> None:
        with self._lock:
            self._db.unlink(missing_ok=True)

    def _shutdown(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.stdin.close()
        process.stdout.close()

    def close(self) -> None:
        with self._lock:
            self._shutdown()


@cache
def get_embedder() -> Embedder:
    embedder = Embedder()
    atexit.register(embedder.close)
    return embedder
