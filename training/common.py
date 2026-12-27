"""Shared pieces for training the "Hey Aegis" wake word model.

The model is an openWakeWord-style classifier (https://github.com/dscripka/openWakeWord, Apache-2.0): it reads
16 embeddings (1.28 s of audio) from openWakeWord's frozen melspectrogram and speech-embedding models, the same
features Aegis computes at run time in src/aegis/wakeword.py.
"""
import os
import pathlib
import subprocess

import numpy as np

SR = 16000
CLIP = 48000  # samples per training clip (3 s): 13 runs of 16 embeddings, ending 80 ms apart
N_FEAT = 16
ROOT = pathlib.Path(__file__).resolve().parent


class Embedder:
    def __init__(self, model_dir):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.intra_op_num_threads = os.cpu_count() or 4
        p = ["CPUExecutionProvider"]
        self.mel = ort.InferenceSession(str(pathlib.Path(model_dir) / "melspectrogram.onnx"), so, providers=p)
        self.emb = ort.InferenceSession(str(pathlib.Path(model_dir) / "embedding_model.onnx"), so, providers=p)

    def __call__(self, clips: np.ndarray) -> np.ndarray:
        """(B, CLIP) int16 -> (B, W, 96) embeddings; embedding j ends at sample end_sample(j)."""
        spec = self.mel.run(None, {"input": clips.astype(np.float32)})[0][:, 0] / 10 + 2  # (B, F, 32)
        starts = range(0, spec.shape[1] - 75, 8)
        win = np.stack([spec[:, s:s + 76] for s in starts], axis=1)  # (B, W, 76, 32)
        b, w = win.shape[:2]
        out = self.emb.run(None, {"input_1": win.reshape(b * w, 76, 32, 1).astype(np.float32)})[0]
        return out.reshape(b, w, 96)


def end_sample(j):
    """Last audio sample (about) that embedding j has heard."""
    return (8 * j + 76) * 160 + 240


def windows(emb):
    """(B, W, 96) -> (B, W-15, 16, 96): every run of 16 consecutive embeddings; run k ends at embedding k+15."""
    w = emb.shape[1]
    return np.stack([emb[:, k:k + N_FEAT] for k in range(w - N_FEAT + 1)], axis=1)


def load_audio(path, sr=SR):
    """Any audio file -> mono int16 at 16 kHz, through ffmpeg."""
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16)


def rms_db(x):
    x = x.astype(np.float32) / 32768
    return 10 * np.log10(np.mean(x ** 2) + 1e-10)


def speech_bounds(x, rel_db=-35):
    """(start, end) samples of the loud part of a TTS clip."""
    f = 160
    n = len(x) // f
    e = (x[:n * f].astype(np.float32).reshape(n, f) / 32768) ** 2
    db = 10 * np.log10(e.mean(1) + 1e-10)
    loud = np.where(db > db.max() + rel_db)[0]
    if len(loud) == 0:
        return 0, len(x)
    return loud[0] * f, (loud[-1] + 1) * f


def colored_noise(n, rng):
    """White, pink or brown noise."""
    kind = rng.integers(3)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(len(spec)) + 1.0
    spec = spec / (f ** (0.5 * kind))
    x = np.fft.irfft(spec, n)
    return x / (np.abs(x).max() + 1e-9)


def reverb(x, rng):
    """A synthetic room: exponentially decaying noise as the impulse response."""
    rt60 = rng.uniform(0.15, 0.8)
    n = int(SR * rt60)
    t = np.arange(n) / SR
    h = rng.standard_normal(n) * np.exp(-6.9 * t / rt60) * rng.uniform(0.1, 0.5)
    h[0] = 1.0
    m = len(x) + n - 1
    y = np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(h, m), m)[:len(x)]
    return y * (np.abs(x).max() / (np.abs(y).max() + 1e-9))


def place(speech, end, rng, noise_pool, p_noise=0.85, p_reverb=0.5):
    """Put a speech clip into a CLIP-long buffer so it ends at `end`, then level, reverb and background noise."""
    s = speech.astype(np.float32)
    if rng.random() < p_reverb:
        s = reverb(s, rng)
    out = np.zeros(CLIP, dtype=np.float32)
    start = end - len(s)
    a, b = max(0, start), min(CLIP, end)
    out[a:b] = s[a - start:b - start]
    level = rng.uniform(-42, -14)  # speech loudness: far away and quiet to close and loud
    cur = rms_db(np.clip(s, -32768, 32767))
    out *= 10 ** ((level - cur) / 20)
    if rng.random() < p_noise:
        out += background(rng, noise_pool, level - rng.uniform(0, 25))
    return np.clip(out, -32768, 32767).astype(np.int16)


def background(rng, noise_pool, level_db):
    """A CLIP-long stretch of background (recorded speech/music, or colored noise) at level_db dBFS."""
    if noise_pool and rng.random() < 0.7:
        src = noise_pool[rng.integers(len(noise_pool))]
        if len(src) > CLIP:
            i = rng.integers(len(src) - CLIP)
            n = src[i:i + CLIP].astype(np.float32)
        else:
            n = np.resize(src, CLIP).astype(np.float32)
    else:
        n = colored_noise(CLIP, rng) * 10000
    cur = rms_db(np.clip(n, -32768, 32767))
    if cur < -80:
        return np.zeros(CLIP, dtype=np.float32)
    return n * 10 ** ((level_db - cur) / 20)
