"""Step 3: train the classifier, measure it, export hey_aegis.onnx. The defaults made the shipped model.

Negatives are our own (features.py) plus openWakeWord's precomputed ACAV100M features (~2000 h of YouTube
audio, downloaded in parts); false wakes per hour are measured on openWakeWord's ~11 h validation set.

    python train.py --features data/features.npz --acav data/acav_*.bin --val data/validation_set_features.npy \
        --out ../src/aegis/models/hey_aegis.onnx
"""
import argparse
import glob

import numpy as np
import torch
from torch import nn

THRESHOLD, FRAMES = 0.6, 2  # what Aegis uses by default


class Net(nn.Module):
    def __init__(self, dim=32, dropout=0.0):
        super().__init__()
        self.f = nn.Sequential(nn.Flatten(), nn.Dropout(dropout), nn.Linear(16 * 96, dim), nn.LayerNorm(dim), nn.ReLU(),
                               nn.Dropout(dropout), nn.Linear(dim, dim), nn.LayerNorm(dim), nn.ReLU(), nn.Linear(dim, 1))

    def forward(self, x):
        return torch.sigmoid(self.f(x))


def load_acav(patterns):
    from features import read_bytes
    parts, bad = [], 0
    for p in patterns:
        for f in sorted(glob.glob(p)):
            data, b = read_bytes(f)
            bad += b
            parts.append(np.frombuffer(data, dtype=np.float16).reshape(-1, 16, 96))
    if bad:
        print(f"warning: {bad} unreadable 4 KB block(s) in the ACAV pieces (zeros)")
    return np.concatenate(parts) if parts else np.zeros((0, 16, 96), np.float16)


def scores(model, x, bs=8192):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(x), bs):
            out.append(model(torch.from_numpy(np.asarray(x[i:i + bs], dtype=np.float32))).numpy()[:, 0])
    model.train()
    return np.concatenate(out) if out else np.zeros(0)


def in_a_row(s, thr, n):
    """Boolean per position: the last n scores all reached thr."""
    ok = s >= thr
    run = np.zeros(len(s), dtype=int)
    c = 0
    for i, v in enumerate(ok):
        c = c + 1 if v else 0
        run[i] = c
    return run >= n


def evaluate(model, pos_test, val_stream, thr=THRESHOLD, n=FRAMES):
    p = scores(model, pos_test.reshape(-1, 16, 96)).reshape(pos_test.shape[:2])
    recall = np.mean([in_a_row(row, thr, n).any() for row in p])
    v = scores(model, val_stream)
    wakes = in_a_row(v, thr, n)
    # count separate wakes: after one, Aegis would be in a conversation, so skip the next 2 s
    count, i = 0, 0
    while i < len(wakes):
        if wakes[i]:
            count += 1
            i += 25
        else:
            i += 1
    hours = len(val_stream) * 0.08 / 3600
    return recall, count / hours, p, v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--acav", nargs="*", default=[])
    ap.add_argument("--val", required=True)
    ap.add_argument("--steps", type=int, default=20000)
    ap.add_argument("--max-neg-weight", type=float, default=50)
    ap.add_argument("--dim", type=int, default=48)
    ap.add_argument("--dropout", type=float, default=0.3)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--max-fph", type=float, default=0.3, help="pick the best model with at most this many false wakes/h")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    torch.manual_seed(0)
    torch.set_num_threads(8)
    rng = np.random.default_rng(0)

    from features import load_npz
    z = load_npz(a.features)
    pos, pos_test, neg_own = z["pos_train"], z["pos_test"], z["neg"]
    acav = load_acav(a.acav)
    from features import read_bytes
    import io
    val = np.load(io.BytesIO(read_bytes(a.val)[0])).astype(np.float32)  # (N, 96): one long stream of embeddings
    val_stream = np.lib.stride_tricks.sliding_window_view(val, (16, 96))[:, 0]
    print(f"positives {len(pos)}, own negatives {len(neg_own)}, ACAV negatives {len(acav)}, "
          f"validation {len(val) * 0.08 / 3600:.1f} h")

    model = Net(a.dim, a.dropout)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.steps, pct_start=0.1)
    bce = nn.BCELoss(reduction="none")
    n_pos, n_own, n_acav = 256, 384, 640 if len(acav) else 0
    if not len(acav):
        n_own = 1024
    best, best_state = None, None
    for step in range(a.steps):
        xb = [pos[rng.integers(len(pos), size=n_pos)], neg_own[rng.integers(len(neg_own), size=n_own)]]
        if n_acav:
            xb.append(acav[np.sort(rng.integers(len(acav), size=n_acav))])
        x = torch.from_numpy(np.concatenate(xb).astype(np.float32))
        y = torch.cat([torch.ones(n_pos), torch.zeros(n_own + n_acav)])
        # negatives count more and more as training goes on: fewer false wakes, at some cost in recall
        wneg = 1 + (a.max_neg_weight - 1) * min(1.0, step / (0.6 * a.steps))
        w = torch.cat([torch.ones(n_pos), torch.full((n_own + n_acav,), wneg)])
        p = model(x)[:, 0].clamp(1e-6, 1 - 1e-6)
        loss = (bce(p, y) * w).sum() / w.sum()
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()
        if (step + 1) % 2000 == 0:
            recall, fph, _, _ = evaluate(model, pos_test, val_stream)
            print(f"step {step + 1}: loss {loss.item():.4f}  recall {recall:.3f}  false wakes/h {fph:.2f}", flush=True)
            # the best model: the most recall within the false-wake budget, else the fewest false wakes
            key = (1, recall) if fph <= a.max_fph else (0, -fph)
            if best is None or key > best:
                best, best_state = key, {k: v.clone() for k, v in model.state_dict().items()}
    if best_state:
        model.load_state_dict(best_state)
    recall, fph, p, v = evaluate(model, pos_test, val_stream)
    print(f"final: recall {recall:.3f} at threshold {THRESHOLD} x{FRAMES} frames, false wakes/h {fph:.2f}")
    for thr in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        r, f, _, _ = evaluate(model, pos_test, val_stream, thr)
        print(f"  threshold {thr}: recall {r:.3f}, false wakes/h {f:.2f}")

    model.eval()
    torch.onnx.export(model, torch.zeros(1, 16, 96), a.out, input_names=["input"], output_names=["score"],
                      dynamic_axes={"input": {0: "batch"}, "score": {0: "batch"}}, opset_version=13, dynamo=False)
    print("saved", a.out)


if __name__ == "__main__":
    main()
