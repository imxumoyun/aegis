"""The "Hey Aegis" detector: openWakeWord's streaming pipeline, run with onnxruntime only.

This follows openWakeWord 0.6.0 (https://github.com/dscripka/openWakeWord, Copyright 2022 David Scripka,
Apache License 2.0): utils.AudioFeatures (melspectrogram -> Google speech_embedding features),
model.Model.predict (the wake word classifier, no score for the first 5 frames, the Silero VAD gate) and vad.VAD.
Only the 80 ms streaming path is kept, so Aegis needs neither scipy, scikit-learn nor tflite-runtime.

The models ship with Aegis (models/, about 6 MB): openWakeWord's melspectrogram and embedding models
(Apache 2.0), Silero VAD (MIT) and hey_aegis.onnx, trained for Aegis with training/ (see models/LICENSE.md).
"""
import collections
import os
import sys
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parent / "models"
WAKE_MODEL = os.environ.get("AEGIS_WAKE_MODEL") or str(MODEL_DIR / "hey_aegis.onnx")
FILES = ["melspectrogram.onnx", "embedding_model.onnx", "silero_vad.onnx"]
FRAME = 1280  # 80 ms at 16 kHz


def models_present() -> bool:
    return all((MODEL_DIR / f).is_file() for f in FILES) and Path(WAKE_MODEL).is_file()


class WakeWord:
    def __init__(self, vad_threshold: float = 0.5, model_dir=MODEL_DIR, wake_model=None):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.inter_op_num_threads = 1
        so.intra_op_num_threads = 1
        so.log_severity_level = 3

        def load(name):
            return ort.InferenceSession(str(Path(model_dir) / name), sess_options=so, providers=["CPUExecutionProvider"])

        self.mel = load("melspectrogram.onnx")
        self.emb = load("embedding_model.onnx")
        self.ww = load(wake_model or WAKE_MODEL)
        self.ww_input = self.ww.get_inputs()[0].name
        self.n_feat = self.ww.get_inputs()[0].shape[1]  # 16 embeddings = 1.28 s
        self.vad_threshold = vad_threshold
        self.vad = load("silero_vad.onnx") if vad_threshold > 0 else None
        self.reset()

    def reset(self):
        self.raw = np.zeros(0, dtype=np.int16)
        self.mel_buf = np.ones((76, 32), dtype=np.float32)
        self.feat = self._embeddings(np.random.randint(-1000, 1000, 16000 * 4).astype(np.int16))
        self.preds = collections.deque(maxlen=30)
        self.vad_h = np.zeros((2, 1, 64), dtype=np.float32)
        self.vad_c = np.zeros((2, 1, 64), dtype=np.float32)
        self.vad_buf = collections.deque(maxlen=125)

    def _melspec(self, x):
        spec = np.squeeze(self.mel.run(None, {"input": x[None].astype(np.float32)})[0])
        return spec / 10 + 2  # openWakeWord's transform, closer to Google's TensorFlow version

    def _embeddings(self, x):
        spec = self._melspec(x)
        windows = [spec[i:i + 76] for i in range(0, spec.shape[0], 8) if spec[i:i + 76].shape[0] == 76]
        batch = np.expand_dims(np.array(windows), -1).astype(np.float32)
        return self.emb.run(None, {"input_1": batch})[0].squeeze()

    def _vad(self, x, frame_size=640):
        scores = []
        for i in range(0, x.shape[0], frame_size):
            chunk = (x[i:i + frame_size] / 32767).astype(np.float32)
            out, self.vad_h, self.vad_c = self.vad.run(None, {"input": chunk[None], "h": self.vad_h, "c": self.vad_c,
                                                             "sr": np.array(16000, dtype=np.int64)})
            scores.append(out[0][0])
        return float(np.mean(scores))

    def predict(self, x: np.ndarray) -> float:
        """Score (0-1) for one 80 ms frame of 16 kHz int16 audio."""
        self.raw = np.concatenate((self.raw, x))[-(FRAME + 480):]
        self.mel_buf = np.vstack((self.mel_buf, self._melspec(self.raw)))[-970:]
        e = self.emb.run(None, {"input_1": self.mel_buf[-76:].astype(np.float32)[None, :, :, None]})[0].squeeze()
        self.feat = np.vstack((self.feat, e))[-120:]
        score = float(self.ww.run(None, {self.ww_input: self.feat[-self.n_feat:][None].astype(np.float32)})[0][0][0])
        if len(self.preds) < 5:
            score = 0.0
        self.preds.append(score)
        if self.vad is not None:
            self.vad_buf.append(self._vad(x))
            frames = list(self.vad_buf)[-7:-4]  # 0.32-0.56 s before this frame, like openWakeWord
            if (max(frames) if frames else 0.0) < self.vad_threshold:
                score = 0.0
        return score


def _compare(path=None):
    """Check against the real openWakeWord (must be installed): same audio, same scores."""
    from openwakeword.model import Model
    rng = np.random.default_rng(0)
    if path:
        import wave
        with wave.open(path) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    else:
        audio = (rng.normal(0, 3000, 16000 * 6)).astype(np.int16)
    np.random.seed(1)
    ref = Model(wakeword_models=[WAKE_MODEL], inference_framework="onnx",
                melspec_model_path=str(MODEL_DIR / "melspectrogram.onnx"),
                embedding_model_path=str(MODEL_DIR / "embedding_model.onnx"), vad_threshold=0.5)
    np.random.seed(1)
    ours = WakeWord(0.5)
    worst, top = 0.0, 0.0
    for i in range(0, len(audio) - FRAME + 1, FRAME):
        f = audio[i:i + FRAME]
        a = list(ref.predict(f).values())[0]
        b = ours.predict(f)
        worst, top = max(worst, abs(a - b)), max(top, a)
    print(f"frames: {len(audio) // FRAME}, highest score: {top:.4f}, largest difference: {worst:.6f}")
    return worst


if __name__ == "__main__":
    if "--compare" in sys.argv:
        args = [a for a in sys.argv[1:] if a != "--compare"]
        sys.exit(0 if _compare(args[0] if args else None) < 1e-3 else 1)
