"""Step 1: synthesize spoken examples with Piper (many English voices of LibriTTS-R).

positives: "Hey Aegis" in several pronunciations ("Eyjis", "Iijis", ...), speeds and voices.
adversarial: phrases that sound close ("hey age", "Aegis" alone, "hey Aziz", ...) and must NOT wake Aegis.

    python generate.py --voice data/en_US-libritts_r-medium.onnx --out data/tts
"""
import argparse
import json
import multiprocessing as mp
import os
import pathlib

import numpy as np

# The name as IPA (eSpeak style, as Piper reads it). "Eyjis" is how Uzbek speakers say it.
NAMES = ["ˈeɪdʒɪs", "ˈeɪdʒɪs", "ˈeɪdʒɪs", "ˈeɪdʒiːs", "ˈiːdʒɪs", "ˈiːdʒɪs", "ˈɛdʒɪs", "ˈeɪdʒəs", "ˈejdʒis"]
HEYS = ["hˈeɪ ", "hˈeɪ ", "hˈeɪ, ", "hˈɛɪ ", "hˈej ", "heɪ "]

# Near misses: (phonemes or text). They are what the model has to learn to ignore.
ADV_PHONEMES = [
    "heɪ", "ˈeɪdʒɪs", "ˈiːdʒɪs", "heɪ ˈeɪdʒ", "heɪ ˈeɪdʒɪz", "heɪ dʒɛs", "heɪ ˈɹiːdʒɪs", "heɪ ɑˈziːz", "heɪ ˈeɪvɪs",
    "heɪ ˈɛlɪs", "heɪ ˈæɡnɪs", "heɪ ˈeɪdʒənt", "heɪ ˈdʒiːzəs", "heɪ ˈdʒɑːɹvɪs", "heɪ ˈeɪdʒiː", "heɪ ˈiːɡəlz",
    "heɪ ˈeɪdʒɪŋ", "heɪ ˈtʃeɪsɪs", "heɪ ˈbeɪsɪs", "heɪ ˈeɪsɪs", "heɪ ˈeɪzi", "ðeɪ ˈeɪdʒɪs", "seɪ ˈeɪdʒɪs",
    "heɪ ˈeɪdʒ ɪz", "heɪ ˈeɪmɪs", "heɪ ɪˈdʒɪpt", "heɪ dʒiːz", "heɪ ˈɡeɪdʒɪs", "heɪ ˈæksɪs", "heɪ ˈeɪkəs",
]
ADV_TEXT = [
    "hey guys", "hey there", "hey Alexis", "hey Jess", "a genius", "ages ago", "hey Siri", "OK Google", "hey Jarvis",
    "hey, it's me", "the agency", "hey Regis", "Egypt", "hey James", "hey Agnes", "hey Ajax", "hey, Elvis",
    "eight cheeses", "hey, eight", "hey, what is", "pages", "basis", "hey, a kiss", "Hey, Aegon", "hey Edith",
    "Asia", "they just", "hey Jim", "agent", "stage is", "hey Mavis", "a Jedi", "hey adios", "anyway this is",
    "hey, ages", "hey, Gus", "okay, this", "say it", "hey, that is", "is this", "a just cause",
]


def load_voice(path, threads=1):
    """A Piper voice with a single-threaded ONNX session (we run many in parallel)."""
    import onnxruntime as ort
    from piper_tts import PiperConfig, PiperVoice
    so = ort.SessionOptions()
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])
    with open(str(path) + ".json", encoding="utf-8") as f:
        cfg = PiperConfig.from_dict(json.load(f))
    return PiperVoice(session=sess, config=cfg)


def speak(voice, item, speaker, rng):
    from piper_tts import SynthesisConfig
    kind, value = item
    if kind == "text":
        phonemes = [p for sent in voice.phonemize(value) for p in sent]
    else:
        phonemes = list(value)
    ids = voice.phonemes_to_ids(phonemes)
    cfg = SynthesisConfig(speaker_id=speaker, length_scale=float(rng.uniform(0.75, 1.35)),
                          noise_scale=float(rng.uniform(0.45, 1.0)), noise_w_scale=float(rng.uniform(0.5, 1.2)))
    audio = voice.phoneme_ids_to_audio(ids, cfg)
    return np.asarray(audio, dtype=np.float32)


def worker(args):
    wid, voice_path, jobs, out = args
    import soxr
    rng = np.random.default_rng(1000 + wid)
    voice = load_voice(voice_path)
    sr = voice.config.sample_rate
    clips, meta = [], []
    for kind, item, speaker in jobs:
        a = speak(voice, item, speaker, rng)
        a = soxr.resample(a, sr, 16000)
        peak = np.abs(a).max() + 1e-9
        clips.append((a / peak * 20000).astype(np.int16))
        meta.append((kind, speaker))
    lens = np.array([len(c) for c in clips])
    np.savez(out / f"part_{wid:02d}.npz", audio=np.concatenate(clips), lens=lens,
             kind=np.array([m[0] for m in meta]), speaker=np.array([m[1] for m in meta]))
    return len(clips)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--positives", type=int, default=16000)
    ap.add_argument("--adversarial", type=int, default=8000)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n_speakers = load_voice(a.voice).config.num_speakers
    rng = np.random.default_rng(0)
    jobs = []
    for _ in range(a.positives):
        ph = HEYS[rng.integers(len(HEYS))] + NAMES[rng.integers(len(NAMES))]
        jobs.append(("pos", ("ph", ph), int(rng.integers(n_speakers))))
    adv = [("ph", p) for p in ADV_PHONEMES] + [("text", t) for t in ADV_TEXT]
    for _ in range(a.adversarial):
        jobs.append(("adv", adv[rng.integers(len(adv))], int(rng.integers(n_speakers))))
    rng.shuffle(jobs)
    chunks = [(i, a.voice, jobs[i::a.jobs], out) for i in range(a.jobs)]
    with mp.get_context("spawn").Pool(a.jobs) as pool:
        done = sum(pool.map(worker, chunks))
    print(f"{done} clips -> {out} ({n_speakers} voices)")


if __name__ == "__main__":
    main()
