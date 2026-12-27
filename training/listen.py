"""Try a wake word model on your microphone: say the phrase a few times and watch the scores.

    python -m aegis ... is not needed: run this with Aegis' own Python, e.g.
    ~/.local/share/uv/tools/aegis/bin/python training/listen.py --seconds 40 [--model path.onnx]
"""
import argparse
import queue
import time

import numpy as np
import sounddevice as sd

from aegis import wakeword


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--model", default=None)
    ap.add_argument("--threshold", type=float, default=0.6)
    ap.add_argument("--frames", type=int, default=2)
    a = ap.parse_args()
    ww = wakeword.WakeWord(0.5, wake_model=a.model)
    q = queue.Queue()
    stream = sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=wakeword.FRAME,
                            callback=lambda d, *_: q.put(d[:, 0].copy()))
    print(f"Listening for {a.seconds:.0f} s. Say the phrase a few times, with pauses.", flush=True)
    t0, run, peak, wakes = time.time(), 0, 0.0, 0
    with stream:
        while time.time() - t0 < a.seconds:
            s = ww.predict(q.get())
            peak = max(peak, s)
            run = run + 1 if s >= a.threshold else 0
            if s >= 0.2:
                print(f"  {time.time() - t0:5.1f}s  score {s:.2f}", flush=True)
            if run == a.frames:
                wakes += 1
                print(f"  {time.time() - t0:5.1f}s  >>> WAKE #{wakes}", flush=True)
    print(f"done: {wakes} wake(s), highest score {peak:.2f}")


if __name__ == "__main__":
    main()
