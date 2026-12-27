"""Step 2: mix the spoken examples into realistic audio and turn everything into 16x96 feature windows.

Each "Hey Aegis" clip is placed in a 3 s buffer, made louder or quieter, sometimes put in a synthetic room, and
mixed with background (your recordings, music or noise). Windows that end just as the phrase ends are positives;
windows that have heard only part of it, the near misses and the --negatives recordings are negatives.

    python features.py --tts data/tts --models ~/.local/state/aegis/models --negatives ~/Music ... --out data/features.npz
"""
import argparse
import pathlib

import numpy as np

from common import CLIP, Embedder, background, colored_noise, end_sample, load_audio, place, speech_bounds, windows

AUDIO_EXT = {".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a", ".webm", ".mp4", ".mkv"}
BATCH = 128


def read_bytes(f, block=4096):
    """The whole file; blocks the disk cannot read (I/O error) come back as zeros, and are counted."""
    import os
    size = os.path.getsize(f)
    buf = bytearray(size)
    bad = 0
    fd = os.open(f, os.O_RDONLY)
    try:
        for p in range(0, size, block):  # block by block: a read that hits a bad block comes back short
            want = min(block, size - p)
            try:
                chunk = os.pread(fd, want, p)
            except OSError:
                chunk = b""
            if len(chunk) < want:
                bad += 1
            buf[p:p + len(chunk)] = chunk
    finally:
        os.close(fd)
    return bytes(buf), bad


def load_npz(f):
    """np.load, tolerant of damage (seen on a machine with flaky RAM or disk).

    Unreadable 4 KB blocks become zeros and checksums are not enforced; both are reported. A few damaged windows
    among hundreds of thousands do not matter for training.
    """
    import io
    import zipfile
    data, bad = read_bytes(f)
    out, crc_bad = {}, []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            with zf.open(info) as fp:
                fp._expected_crc = None
                raw = fp.read()
            if zipfile.crc32(raw) != info.CRC:
                crc_bad.append(info.filename)
            out[info.filename[:-4]] = np.load(io.BytesIO(raw))
    if bad or crc_bad:
        print(f"warning: {f}: {bad} unreadable 4 KB block(s), bad checksum in {crc_bad or 'none'}")
    return out


def read_tts(folder):
    clips, kinds, speakers = [], [], []
    for f in sorted(pathlib.Path(folder).glob("part_*.npz")):
        z = load_npz(f)
        for a, k, s in zip(np.split(z["audio"], np.cumsum(z["lens"])[:-1]), z["kind"], z["speaker"]):
            clips.append(a)
            kinds.append(str(k))
            speakers.append(int(s))
    return clips, kinds, speakers


def read_recordings(paths, max_seconds):
    files = []
    for p in map(pathlib.Path, paths):
        files += [f for f in p.rglob("*") if f.suffix.lower() in AUDIO_EXT] if p.is_dir() else [p]
    out, total = [], 0
    for f in sorted(files):
        try:
            a = load_audio(f)
        except Exception:
            continue
        if len(a) < 16000:
            continue
        out.append(a)
        total += len(a)
        if total > max_seconds * 16000:
            break
    print(f"recordings: {len(out)} files, {total / 16000 / 3600:.2f} h")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tts", required=True)
    ap.add_argument("--models", required=True, help="folder with melspectrogram.onnx and embedding_model.onnx")
    ap.add_argument("--negatives", nargs="*", default=[], help="audio files or folders without the wake phrase")
    ap.add_argument("--rounds", type=int, default=2, help="noisy copies of each positive")
    ap.add_argument("--max-hours", type=float, default=6)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(7)
    emb = Embedder(a.models)
    recs = read_recordings(a.negatives, a.max_hours * 3600)
    clips, kinds, speakers = read_tts(a.tts)
    ends = np.array([end_sample(k + 15) for k in range(13)])  # where each of the 13 windows of a clip ends

    pos_train, pos_test, neg = [], [], []
    batch, info = [], []

    def flush():
        if not batch:
            return
        w = windows(emb(np.stack(batch))).astype(np.float16)  # (B, 13, 16, 96)
        assert w.shape[1] == len(ends), w.shape
        for i, (kind, pe, test) in enumerate(info):
            if kind == "pos":
                if test:  # 7 consecutive windows around the phrase end, to score "N frames in a row"
                    k0 = int(np.searchsorted(ends, pe - 2560))
                    pos_test.append(w[i, k0:k0 + 7].copy())
                else:
                    good = (ends >= pe - 1280) & (ends <= pe + 2400)
                    pos_train.append(w[i, good])
                    early = np.where(ends <= pe - 4800)[0]  # heard only "hey ae..": must stay quiet
                    if len(early):
                        neg.append(w[i, rng.choice(early, min(2, len(early)), replace=False)])
            else:
                neg.append(w[i].copy())  # a copy: a view would keep the whole batch alive
        batch.clear()
        info.clear()

    def add(clip, kind, pe=0, test=False):
        batch.append(clip)
        info.append((kind, pe, test))
        if len(batch) >= BATCH:
            flush()

    for n, (c, kind, spk) in enumerate(zip(clips, kinds, speakers)):
        s, e = speech_bounds(c)
        speech = c[max(0, s - 800):e + 800]
        tail = len(c[e:e + 800])
        if kind == "pos":
            test = spk % 10 == 0  # voices never seen in training
            for _ in range(1 if test else a.rounds):
                pe = int(rng.integers(33000, 38500))
                add(place(speech, pe + tail, rng, recs), "pos", pe, test)
        else:
            pe = int(rng.integers(30000, 47000))
            add(place(speech, pe + tail, rng, recs), "adv")
        if n % 2000 == 0:
            print(f"  tts {n}/{len(clips)}", flush=True)

    for r in recs:  # the recordings themselves, cut into 3 s pieces, at random loudness
        for i in range(0, len(r) - CLIP, CLIP):
            x = r[i:i + CLIP].astype(np.float32) * 10 ** (rng.uniform(-20, 6) / 20)
            add(np.clip(x, -32768, 32767).astype(np.int16), "rec")
    for _ in range(1500):  # silence, hum and noise at many levels
        x = colored_noise(CLIP, rng) * 10 ** (rng.uniform(1, 4))
        if rng.random() < 0.5:
            x = x + background(rng, recs, rng.uniform(-60, -20))
        add(np.clip(x, -32768, 32767).astype(np.int16), "noise")
    flush()

    def cat(lst):
        return np.concatenate([x.reshape(-1, 16, 96) for x in lst]).astype(np.float16)

    pos_train, neg = cat(pos_train), cat(neg)
    pos_test = np.stack(pos_test).astype(np.float16)
    np.savez(a.out, pos_train=pos_train, pos_test=pos_test, neg=neg)
    print(f"positives {len(pos_train)} (+{len(pos_test)} test clips), negatives {len(neg)} -> {a.out}")


if __name__ == "__main__":
    main()
