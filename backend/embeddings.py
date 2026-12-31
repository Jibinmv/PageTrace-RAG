"""Local MiniLM tokenization, attention-masked pooling and normalization."""

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from backend.config import Settings
from backend.errors import Problem


class MiniLM:
    def __init__(self, cfg: Settings):
        self.tokenizer = Tokenizer.from_file(str(cfg.tokenizer))
        self.tokenizer.enable_padding()
        self.tokenizer.no_truncation()
        options = ort.SessionOptions()
        options.intra_op_num_threads = cfg.threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(cfg.model), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        batch = self.tokenizer.encode_batch(texts)
        if len(batch[0].ids) > 256:
            raise Problem(422, "token_limit", "Text exceeds MiniLM's 256-token input limit.")
        inputs = {
            key: np.array([getattr(row, attr) for row in batch], dtype=np.int64)
            for key, attr in (
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            )
        }
        hidden = self.session.run(None, inputs)[0]
        mask = inputs["attention_mask"][:, :, None].astype(np.float32)
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Invalid embedding output")
        return pooled / norms
