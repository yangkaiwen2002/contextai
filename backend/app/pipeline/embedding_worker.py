"""Offline model process. Protocol: one request and one response per line."""

from __future__ import annotations

import base64
import contextlib
import json
import sys


def main() -> None:
    # Reserve stdout for framed responses even if an imported package prints.
    wire = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        import torch
        from sentence_transformers import SentenceTransformer

        path, device = sys.argv[1:3]
        if device == "auto":
            if torch.cuda.is_available():
                device = "cuda"
            elif torch.backends.mps.is_available():
                device = "mps"
            else:
                device = "cpu"
        if device not in {"mps", "cpu", "cuda"}:
            raise ValueError("Unsupported embedding device")
        model = SentenceTransformer(
            path,
            device=device,
            local_files_only=True,
            trust_remote_code=False,
            model_kwargs={"dtype": torch.float32 if device == "cpu" else torch.float16},
            processor_kwargs={"padding_side": "left"},
        )
        model.max_seq_length = 1024
        for line in sys.stdin:
            request = json.loads(line)
            # Qwen3-Embedding ships a retrieval instruction for queries only.
            vectors = model.encode(
                request["texts"],
                prompt_name="query" if request["query"] else None,
                normalize_embeddings=True,
                show_progress_bar=False,
                batch_size=8,
            )
            payload = base64.b64encode(vectors.astype("<f4").tobytes())
            print(payload.decode("ascii"), file=wire, flush=True)


if __name__ == "__main__":
    main()
